"""pytest plugin, loaded automatically through the `pytest11` entry point.

Provides markers, directory-based categorisation and the fixtures that wire the shared test
infrastructure. A service only has to define an `application_definition` fixture:

```python
@pytest.fixture(scope="session")
def application_definition() -> ApplicationDefinition:
    return ApplicationDefinition(create_app=build_app, containers=("postgres", "rabbitmq"))
```
"""

import inspect
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from platform_testing.auth import FakeJwtIssuer
from platform_testing.containers import (
    ContainerFixture,
    DockerUnavailableError,
    KeycloakFixture,
    MongoFixture,
    PostgresFixture,
    RabbitMqFixture,
    RedisFixture,
)
from platform_testing.containers.lifecycle import remove_started_containers
from platform_testing.faker import seed_fakes
from platform_testing.http_server import FakeHttpServer
from platform_testing.live_server import LiveServer
from platform_testing.options import TestingOptions
from platform_testing.shared_fixture import ApplicationDefinition, SharedFixture

MARKERS = (
    "unit: fast, isolated test without infrastructure",
    "integration: needs Docker containers (PostgreSQL, MongoDB, RabbitMQ, Redis, Keycloak)",
    "keycloak: needs the Keycloak container with the project realm imported",
    "end_to_end: exercises the whole application through its public interface",
    "load_test: load or performance test, excluded from normal runs",
    "skip_ci: runs locally only",
    "bug(id): regression test for the numbered bug",
    "feature(id): test belonging to the numbered feature",
)

_DIRECTORY_CATEGORIES = {
    "unit": "unit",
    "integration": "integration",
    "end_to_end": "end_to_end",
    "end-to-end": "end_to_end",
}


def pytest_configure(config: pytest.Config) -> None:
    for marker in MARKERS:
        config.addinivalue_line("markers", marker)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Adds category markers from the directory name and puts shared-fixture tests on one loop.

    The shared fixture owns database pools and the running app, which are bound to the event
    loop that created them, so every test using it must run on the session-scoped loop.
    """
    session_loop = pytest.mark.asyncio(loop_scope="session")
    for item in items:
        for part in _relative_parts(item.path, config.rootpath):
            category = _DIRECTORY_CATEGORIES.get(part)
            if category is not None and item.get_closest_marker(category) is None:
                item.add_marker(getattr(pytest.mark, category))
        fixture_names = getattr(item, "fixturenames", ())
        function = getattr(item, "obj", None)
        if "shared_fixture" in fixture_names and inspect.iscoroutinefunction(function):
            item.add_marker(session_loop, append=False)


def pytest_sessionfinish() -> None:
    """Force-removes any test container still running, including after an interrupted run."""
    remove_started_containers()


def _relative_parts(path: Path, root: Path) -> tuple[str, ...]:
    try:
        return path.relative_to(root).parts[:-1]
    except ValueError:
        return path.parts[:-1]


@pytest.fixture(scope="session")
def testing_options() -> TestingOptions:
    options = TestingOptions()
    if options.seed is not None:
        seed_fakes(options.seed)
    return options


@pytest.fixture(scope="session")
def application_definition() -> ApplicationDefinition:
    """Override in the service's `conftest.py`."""
    pytest.fail(
        "Define a session-scoped `application_definition` fixture returning an "
        "ApplicationDefinition to use the shared integration fixtures.",
        pytrace=False,
    )


@pytest.fixture(scope="session")
def jwt_issuer() -> FakeJwtIssuer:
    """A fake identity provider for tests that only need tokens (no application)."""
    return FakeJwtIssuer()


@pytest.fixture
def fake_http_server() -> Iterator[FakeHttpServer]:
    """A fresh fake HTTP server per test."""
    server = FakeHttpServer().start()
    try:
        yield server
    finally:
        server.stop()


def _run[T: ContainerFixture](container: T, options: TestingOptions) -> Iterator[T]:
    try:
        container.start()
    except DockerUnavailableError as error:
        if options.require_docker:
            raise
        pytest.skip(str(error))
    try:
        yield container
    finally:
        container.stop()


@pytest.fixture(scope="session")
def postgres_container(testing_options: TestingOptions) -> Iterator[PostgresFixture]:
    yield from _run(PostgresFixture(testing_options.postgres_image), testing_options)


@pytest.fixture(scope="session")
def mongo_container(testing_options: TestingOptions) -> Iterator[MongoFixture]:
    yield from _run(MongoFixture(testing_options.mongo_image), testing_options)


@pytest.fixture(scope="session")
def rabbitmq_container(testing_options: TestingOptions) -> Iterator[RabbitMqFixture]:
    yield from _run(RabbitMqFixture(testing_options.rabbitmq_image), testing_options)


@pytest.fixture(scope="session")
def redis_container(testing_options: TestingOptions) -> Iterator[RedisFixture]:
    yield from _run(RedisFixture(testing_options.redis_image), testing_options)


@pytest.fixture(scope="session")
def keycloak_realm_file() -> Path:
    """Override in the service's `conftest.py` with the realm export to import."""
    pytest.fail(
        "Define a session-scoped `keycloak_realm_file` fixture returning the realm JSON path "
        "to use the Keycloak container fixture.",
        pytrace=False,
    )


@pytest.fixture(scope="session")
def keycloak_container(
    testing_options: TestingOptions, keycloak_realm_file: Path
) -> Iterator[KeycloakFixture]:
    """A Keycloak server with the realm imported; tests log in with `login_as`."""
    keycloak = KeycloakFixture(testing_options.keycloak_image, realm_file=keycloak_realm_file)
    yield from _run(keycloak, testing_options)


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def shared_fixtures() -> AsyncIterator[dict[int, SharedFixture]]:
    """One running `SharedFixture` per `application_definition`, stopped at session end."""
    registry: dict[int, SharedFixture] = {}
    try:
        yield registry
    finally:
        for shared in registry.values():
            await shared.stop()


@pytest_asyncio.fixture(loop_scope="session")
async def shared_fixture(
    application_definition: ApplicationDefinition,
    testing_options: TestingOptions,
    shared_fixtures: dict[int, SharedFixture],
) -> AsyncIterator[SharedFixture]:
    """Containers, fake services and the running application for this suite's definition.

    Keyed by definition identity: suites that define different applications must not share
    one running app, even within the same session.
    """
    key = id(application_definition)
    shared = shared_fixtures.get(key)
    if shared is None:
        shared = SharedFixture(application_definition, testing_options)
        try:
            await shared.start()
        except DockerUnavailableError as error:
            if testing_options.require_docker:
                raise
            pytest.skip(str(error))
        shared_fixtures[key] = shared
    yield shared


@pytest_asyncio.fixture(loop_scope="session")
async def integration_test(shared_fixture: SharedFixture) -> AsyncIterator[SharedFixture]:
    """Seeds before the test and resets all infrastructure state afterwards."""
    await shared_fixture.seed()
    try:
        yield shared_fixture
    finally:
        await shared_fixture.cleanup()


@pytest_asyncio.fixture(loop_scope="session")
async def guest_client(integration_test: SharedFixture) -> AsyncIterator[httpx.AsyncClient]:
    client = integration_test.factory.guest_client()
    try:
        yield client
    finally:
        await client.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def admin_client(integration_test: SharedFixture) -> AsyncIterator[httpx.AsyncClient]:
    client = integration_test.factory.admin_client()
    try:
        yield client
    finally:
        await client.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def user_client(integration_test: SharedFixture) -> AsyncIterator[httpx.AsyncClient]:
    client = integration_test.factory.normal_user_client()
    try:
        yield client
    finally:
        await client.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def live_server(integration_test: SharedFixture) -> AsyncIterator[LiveServer]:
    """The running application on a real loopback socket, for end-to-end tests."""
    server = LiveServer(integration_test.factory.app, jwt_issuer=integration_test.jwt_issuer)
    await server.start()
    try:
        yield server
    finally:
        await server.stop()


@pytest_asyncio.fixture(loop_scope="session")
async def live_client(live_server: LiveServer) -> httpx.AsyncClient:
    return live_server.guest_client()


@pytest_asyncio.fixture(loop_scope="session")
async def live_admin_client(live_server: LiveServer) -> httpx.AsyncClient:
    return live_server.admin_client()


@pytest_asyncio.fixture(loop_scope="session")
async def live_user_client(live_server: LiveServer) -> httpx.AsyncClient:
    return live_server.normal_user_client()
