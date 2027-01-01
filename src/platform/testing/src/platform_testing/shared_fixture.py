"""Everything an integration or end-to-end test needs, started once per test session."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from logging import getLogger
from typing import Literal, Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from platform_testing.auth import FakeJwtIssuer
from platform_testing.containers import (
    ContainerFixture,
    MongoFixture,
    PostgresFixture,
    RabbitMqFixture,
    RedisFixture,
)
from platform_testing.factory import AppConfigurator, ApplicationFactory, CreateApp
from platform_testing.http_server import FakeHttpServer
from platform_testing.messages import MessageSpy
from platform_testing.options import TestingOptions

logger = getLogger(__name__)

type ContainerKind = Literal["postgres", "mongo", "rabbitmq", "redis"]
type Seeder = Callable[["SharedFixture"], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class ApplicationDefinition:
    """What a service tells the shared fixture about itself (return it from the
    `application_definition` fixture).

    Attributes:
        create_app: Builds the FastAPI application (sync or async).
        containers: Infrastructure the service needs; only these are started.
        environment: Extra environment overrides; they win over the generated ones.
        configurators: Hooks that tweak the created app (dependency overrides, ...).
        seeders: Run before every test, after the previous test's cleanup.
        use_fake_auth: Point Keycloak settings at the fake identity provider.
        preserved_tables: PostgreSQL tables the per-test reset must keep.
        mongo_database_name: Database used when `mongo` is requested.
        jwt_issuer: Optional issuer for applications requiring specific token claims.
    """

    create_app: CreateApp
    containers: tuple[ContainerKind, ...] = ()
    environment: Mapping[str, str] = field(default_factory=dict)
    configurators: tuple[AppConfigurator, ...] = ()
    seeders: tuple[Seeder, ...] = ()
    use_fake_auth: bool = True
    preserved_tables: tuple[str, ...] = ()
    mongo_database_name: str = "test"
    jwt_issuer: FakeJwtIssuer | None = None


class SharedFixture:
    """Owns the containers, the fake HTTP server, the fake identity provider and the app.

    Created once per session. Per-test isolation is `cleanup()` (reset all infrastructure
    state) followed by `seed()`, which the `integration_test` fixture runs for you.
    """

    def __init__(
        self, definition: ApplicationDefinition, options: TestingOptions | None = None
    ) -> None:
        self.definition = definition
        self.options = options or TestingOptions()
        self.http_server = FakeHttpServer()
        self.jwt_issuer = definition.jwt_issuer or FakeJwtIssuer()
        self.containers: dict[ContainerKind, ContainerFixture] = {
            kind: self._create_container(kind) for kind in dict.fromkeys(definition.containers)
        }
        self.factory = ApplicationFactory(
            definition.create_app,
            configurators=definition.configurators,
            jwt_issuer=self.jwt_issuer,
        )

    def container(self, kind: ContainerKind) -> ContainerFixture:
        try:
            return self.containers[kind]
        except KeyError:
            message = f"The {kind} container was not requested in ApplicationDefinition.containers."
            raise KeyError(message) from None

    async def start(self) -> Self:
        """Starts containers, the fake server, then the application.

        Raises:
            DockerUnavailableError: When a container cannot start.
        """
        try:
            for container in self.containers.values():
                await asyncio.to_thread(container.start)
            self.http_server.start()
            self._serve_identity_provider()
            self.factory.with_environment(self._environment())
            await self.factory.start()
        except BaseException:
            await self.stop()
            raise
        return self

    async def stop(self) -> None:
        # Containers are stopped even when the application or fake server fails to shut down,
        # so a teardown error never leaves Docker containers running.
        try:
            await self.factory.stop()
            self.http_server.stop()
        finally:
            await asyncio.gather(
                *(asyncio.to_thread(container.stop) for container in self.containers.values())
            )

    async def cleanup(self) -> None:
        """Removes data and messages written by the previous test."""
        await asyncio.gather(*(container.reset() for container in self.containers.values()))
        self.http_server.reset()
        self._serve_identity_provider()

    async def seed(self) -> None:
        for seeder in self.definition.seeders:
            await seeder(self)

    async def execute_db[T](self, action: Callable[[AsyncSession], Awaitable[T]]) -> T:
        """Runs `action` in a new session and transaction, committing when it succeeds."""
        sessions = await self.factory.container.get(async_sessionmaker[AsyncSession])
        async with sessions.begin() as session:
            return await action(session)

    async def execute_db_and_roll_back[T](
        self, action: Callable[[AsyncSession], Awaitable[T]]
    ) -> T:
        """Runs `action` in a transaction that is always rolled back, so it leaves no state."""
        sessions = await self.factory.container.get(async_sessionmaker[AsyncSession])
        async with sessions() as session:
            transaction = await session.begin()
            try:
                return await action(session)
            finally:
                await transaction.rollback()

    async def insert_db(self, *entities: object) -> None:
        async def add(session: AsyncSession) -> None:
            session.add_all(entities)

        await self.execute_db(add)

    async def find_db[T](self, model: type[T], key: object) -> T | None:
        async def find(session: AsyncSession) -> T | None:
            return await session.get(model, key)

        return await self.execute_db(find)

    def spy_on(self, *message_types: type) -> MessageSpy:
        """A broker spy for integration events; needs the `rabbitmq` container."""
        return MessageSpy(self.container("rabbitmq").connection_string, message_types)

    def _serve_identity_provider(self) -> None:
        if self.definition.use_fake_auth:
            self.jwt_issuer.serve_jwks(self.http_server)

    def _environment(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for container in self.containers.values():
            values.update(container.environment())
        if self.definition.use_fake_auth:
            values.update(self.jwt_issuer.environment(self.http_server))
        values["FAKE_HTTP_SERVER_URL"] = self.http_server.url
        values.update(self.definition.environment)
        return values

    def _create_container(self, kind: ContainerKind) -> ContainerFixture:
        match kind:
            case "postgres":
                return PostgresFixture(
                    self.options.postgres_image, preserved_tables=self.definition.preserved_tables
                )
            case "mongo":
                return MongoFixture(
                    self.options.mongo_image, database_name=self.definition.mongo_database_name
                )
            case "rabbitmq":
                return RabbitMqFixture(self.options.rabbitmq_image)
            case "redis":
                return RedisFixture(self.options.redis_image)
