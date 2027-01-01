"""Hosts the application under test in-process (WebApplicationFactory equivalent)."""

import inspect
import os
from collections.abc import Awaitable, Callable, Iterable, Mapping
from contextlib import AsyncExitStack
from logging import getLogger
from typing import Any, Self, cast

import httpx
from asgi_lifespan import LifespanManager
from dishka import AsyncContainer
from fastapi import FastAPI

from platform_abstractions.commands import Command, CommandBus
from platform_abstractions.messages import ExternalEventBus
from platform_abstractions.queries import Query, QueryBus
from platform_testing.auth import FakeJwtIssuer
from platform_testing.constants import ADMIN_USER, NORMAL_USER, TEST_BASE_URL, FakeUser

logger = getLogger(__name__)

type CreateApp = Callable[[], FastAPI | Awaitable[FastAPI]]
type AppConfigurator = Callable[[FastAPI], None]


class ApplicationFactory:
    """Starts the real application (lifespan included) inside the test process.

    Environment overrides are applied before `create_app` runs, so the application's normal
    settings classes pick them up, and are restored on `stop`. Requests go through
    `httpx.ASGITransport`: no socket, but the full middleware/dependency/handler stack.
    """

    def __init__(
        self,
        create_app: CreateApp,
        *,
        environment: Mapping[str, str] | None = None,
        configurators: Iterable[AppConfigurator] = (),
        jwt_issuer: FakeJwtIssuer | None = None,
    ) -> None:
        self._create_app = create_app
        self._environment: dict[str, str] = dict(environment or {})
        self._configurators: list[AppConfigurator] = list(configurators)
        self._issuer = jwt_issuer
        self._app: FastAPI | None = None
        self._clients: list[httpx.AsyncClient] = []
        self._stack: AsyncExitStack | None = None

    @property
    def app(self) -> FastAPI:
        if self._app is None:
            message = "The application is not started; await start() first."
            raise RuntimeError(message)
        return self._app

    def with_environment(self, values: Mapping[str, str]) -> Self:
        """Adds environment overrides; must be called before `start`."""
        self._require_stopped()
        self._environment.update(values)
        return self

    def configure_app(self, configurator: AppConfigurator) -> Self:
        """Registers a hook that receives the created app before its lifespan starts.

        Use it for `app.dependency_overrides`, extra routes or swapping `app.state` services.
        """
        self._require_stopped()
        self._configurators.append(configurator)
        return self

    async def start(self) -> Self:
        self._require_stopped()
        stack = AsyncExitStack()
        try:
            stack.callback(self._restore_environment, self._apply_environment())
            created = self._create_app()
            app = await created if inspect.isawaitable(created) else created
            for configurator in self._configurators:
                configurator(app)
            await stack.enter_async_context(LifespanManager(app))
        except BaseException:
            await stack.aclose()
            raise
        self._app = app
        self._stack = stack
        return self

    async def stop(self) -> None:
        for client in self._clients:
            await client.aclose()
        self._clients.clear()
        if self._stack is not None:
            await self._stack.aclose()
        self._stack = None
        self._app = None

    async def __aenter__(self) -> Self:
        return await self.start()

    async def __aexit__(self, *_: object) -> None:
        await self.stop()

    def create_client(
        self,
        user: FakeUser | None = None,
        *,
        token: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> httpx.AsyncClient:
        """Creates a client bound to the app; closed automatically on `stop`.

        Args:
            user: Authenticates as this identity (needs a `jwt_issuer`).
            token: A ready-made bearer token (wins over `user`).
            headers: Extra default headers.
        """
        request_headers = dict(headers or {})
        if token is None and user is not None:
            if self._issuer is None:
                message = "Authenticated clients need an ApplicationFactory(jwt_issuer=...)."
                raise RuntimeError(message)
            token = self._issuer.issue(user)
        if token is not None:
            request_headers["Authorization"] = f"Bearer {token}"
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url=TEST_BASE_URL,
            headers=request_headers,
        )
        self._clients.append(client)
        return client

    def guest_client(self) -> httpx.AsyncClient:
        return self.create_client()

    def admin_client(self) -> httpx.AsyncClient:
        return self.create_client(ADMIN_USER)

    def normal_user_client(self) -> httpx.AsyncClient:
        return self.create_client(NORMAL_USER)

    @property
    def container(self) -> AsyncContainer:
        """The application's dishka container (installed by `setup_dishka`)."""
        container = getattr(self.app.state, "dishka_container", None)
        if container is None:
            message = "The app has no dishka container; call setup_dishka(container, app)."
            raise RuntimeError(message)
        return cast("AsyncContainer", container)

    async def execute_scope[T](self, action: Callable[[AsyncContainer], Awaitable[T]]) -> T:
        """Runs `action` inside a fresh request scope (like a request handler would)."""
        async with self.container() as scope:
            return await action(scope)

    async def send_command[T](self, command: Command[T]) -> T:
        """Dispatches `command` through the application's `CommandBus`."""
        return await self.execute_scope(lambda scope: _send(scope, CommandBus, command))

    async def send_query[T](self, query: Query[T]) -> T:
        """Dispatches `query` through the application's `QueryBus`."""
        return await self.execute_scope(lambda scope: _send(scope, QueryBus, query))

    async def publish_external(self, message: object) -> None:
        """Publishes an integration event through the application's `ExternalEventBus`."""

        async def publish(scope: AsyncContainer) -> None:
            bus = await scope.get(ExternalEventBus)
            await bus.publish(message)

        await self.execute_scope(publish)

    def _require_stopped(self) -> None:
        if self._app is not None:
            message = "The application is already started."
            raise RuntimeError(message)

    def _apply_environment(self) -> dict[str, str | None]:
        previous: dict[str, str | None] = {}
        for key, value in self._environment.items():
            previous[key] = os.environ.get(key)
            os.environ[key] = value
        return previous

    @staticmethod
    def _restore_environment(previous: dict[str, str | None]) -> None:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


async def _send(scope: AsyncContainer, bus_type: type[Any], message: Any) -> Any:  # noqa: ANN401
    bus = await scope.get(bus_type)
    return await bus.send(message)
