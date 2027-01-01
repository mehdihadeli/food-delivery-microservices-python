import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any, cast

import pytest
from dishka import Provider, Scope, make_async_container, provide
from dishka.integrations.fastapi import FastapiProvider, setup_dishka
from fastapi import Depends, FastAPI

from platform_abstractions.commands import Command, CommandBus
from platform_abstractions.messages import ExternalEventBus
from platform_abstractions.queries import Query, QueryBus
from platform_security import CurrentPrincipal, add_security, require_roles
from platform_testing import (
    ADMIN_USER,
    NORMAL_USER,
    ApplicationFactory,
    FakeJwtIssuer,
    assert_response,
)
from platform_testing.shared_fixture import ApplicationDefinition, SharedFixture
from platform_web.problem_details import add_problem_details

ENV_KEY = "PLATFORM_TESTING_PROBE"


class Ping(Command[str]):
    def __init__(self, text: str) -> None:
        self.text = text


class WhoAmI(Query[str]):
    pass


class Bus:
    def __init__(self) -> None:
        self.published: list[object] = []

    async def send(self, message: Ping | WhoAmI) -> str:
        return f"pong:{message.text}" if isinstance(message, Ping) else "me"

    async def publish(self, message: object, **_: object) -> None:
        self.published.append(message)


BUS = Bus()


class BusProvider(Provider):
    scope = Scope.APP

    @provide
    def command_bus(self) -> CommandBus:
        return cast("Any", BUS)

    @provide
    def query_bus(self) -> QueryBus:
        return cast("Any", BUS)

    @provide
    def external_bus(self) -> ExternalEventBus:
        return cast("Any", BUS)


def build_app(issuer: FakeJwtIssuer, log: list[str]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        log.append(f"started:{os.environ.get(ENV_KEY)}")
        yield
        log.append("stopped")

    app = FastAPI(lifespan=lifespan)
    add_problem_details(app)
    add_security(app, validator=issuer.validator())
    setup_dishka(make_async_container(BusProvider(), FastapiProvider()), app)

    @app.get("/me")
    async def me(principal: CurrentPrincipal) -> dict[str, str]:
        return {"sub": principal.subject}

    @app.get("/admin", dependencies=[Depends(require_roles("admin"))])
    async def admin() -> dict[str, bool]:
        return {"ok": True}

    return app


@pytest.fixture
def issuer() -> FakeJwtIssuer:
    return FakeJwtIssuer()


@pytest.fixture
def log() -> list[str]:
    return []


@pytest.fixture
def factory(issuer: FakeJwtIssuer, log: list[str]) -> ApplicationFactory:
    return ApplicationFactory(lambda: build_app(issuer, log), jwt_issuer=issuer)


async def should_use_supplied_issuer_when_application_definition_provides_one(
    issuer: FakeJwtIssuer, log: list[str]
) -> None:
    shared = SharedFixture(
        ApplicationDefinition(create_app=lambda: build_app(issuer, log), jwt_issuer=issuer)
    )

    assert shared.jwt_issuer is issuer
    async with shared.factory:
        response = await shared.factory.admin_client().get("/me")
    assert response.status_code == 200


async def should_run_lifespan_and_environment_when_started_and_stopped(
    factory: ApplicationFactory, log: list[str]
) -> None:
    factory.with_environment({ENV_KEY: "on"})

    async with factory:
        assert log == ["started:on"]
        assert os.environ[ENV_KEY] == "on"

    assert log == ["started:on", "stopped"]
    assert ENV_KEY not in os.environ


async def should_restore_previous_value_when_environment_overrides_an_existing_key(
    factory: ApplicationFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV_KEY, "original")
    factory.with_environment({ENV_KEY: "override"})

    async with factory:
        assert os.environ[ENV_KEY] == "override"

    assert os.environ[ENV_KEY] == "original"


async def should_support_async_app_creation_when_create_app_is_a_coroutine(
    issuer: FakeJwtIssuer, log: list[str]
) -> None:
    async def create() -> FastAPI:
        return build_app(issuer, log)

    async with ApplicationFactory(create, jwt_issuer=issuer) as running:
        response = await running.guest_client().get("/me")

    assert response.status_code == 401


async def should_let_hooks_change_the_app_when_configurators_are_registered(
    factory: ApplicationFactory,
) -> None:
    seen: list[FastAPI] = []

    def add_route(app: FastAPI) -> None:
        seen.append(app)

        @app.get("/extra")
        async def extra() -> dict[str, int]:
            return {"n": 1}

    factory.configure_app(add_route)

    async with factory:
        response = await factory.guest_client().get("/extra")

    assert len(seen) == 1
    assert_response(response).has_status(200).has_json({"n": 1})


async def should_authenticate_clients_when_user_identities_are_used(
    factory: ApplicationFactory,
) -> None:
    async with factory:
        guest = await factory.guest_client().get("/me")
        admin = await factory.admin_client().get("/me")
        normal_user = await factory.normal_user_client().get("/admin")
        admin_only = await factory.admin_client().get("/admin")

    assert_response(guest).has_status(401)
    assert_response(admin).has_status(200).has_json({"sub": ADMIN_USER.user_id})
    assert_response(normal_user).has_status(403)
    assert_response(admin_only).has_status(200)
    assert NORMAL_USER.role == "user"


async def should_send_explicit_token_when_token_is_given(
    factory: ApplicationFactory, issuer: FakeJwtIssuer
) -> None:
    async with factory:
        client = factory.create_client(token=issuer.issue(NORMAL_USER))
        response = await client.get("/me")

    assert_response(response).has_json({"sub": NORMAL_USER.user_id})


async def should_dispatch_through_buses_when_helpers_are_used(factory: ApplicationFactory) -> None:
    async with factory:
        assert await factory.send_command(Ping("a")) == "pong:a"
        assert await factory.send_query(WhoAmI()) == "me"
        await factory.publish_external({"event": 1})

    assert BUS.published == [{"event": 1}]


async def should_resolve_services_when_executing_in_a_scope(factory: ApplicationFactory) -> None:
    async with factory:
        bus = await factory.execute_scope(lambda scope: scope.get(CommandBus))

    assert bus is BUS


async def should_fail_clearly_when_authenticated_client_has_no_issuer(log: list[str]) -> None:
    issuer = FakeJwtIssuer()
    async with ApplicationFactory(lambda: build_app(issuer, log)) as running:
        with pytest.raises(RuntimeError, match="jwt_issuer"):
            running.admin_client()


async def should_fail_clearly_when_used_before_start(factory: ApplicationFactory) -> None:
    with pytest.raises(RuntimeError, match="not started"):
        _ = factory.app


async def should_reject_changes_when_already_started(factory: ApplicationFactory) -> None:
    async with factory:
        with pytest.raises(RuntimeError, match="already started"):
            factory.with_environment({"A": "b"})
        with pytest.raises(RuntimeError, match="already started"):
            await factory.start()


async def should_restore_environment_when_start_fails(issuer: FakeJwtIssuer) -> None:
    def broken() -> FastAPI:
        message = "boom"
        raise ValueError(message)

    failing = ApplicationFactory(broken, environment={ENV_KEY: "x"}, jwt_issuer=issuer)

    with pytest.raises(ValueError, match="boom"):
        await failing.start()

    assert ENV_KEY not in os.environ


async def should_explain_missing_container_when_app_has_no_dishka(issuer: FakeJwtIssuer) -> None:
    async with ApplicationFactory(FastAPI, jwt_issuer=issuer) as running:
        with pytest.raises(RuntimeError, match="dishka"):
            _ = running.container
