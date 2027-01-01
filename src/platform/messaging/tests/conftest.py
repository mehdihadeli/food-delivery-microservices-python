"""Shared fixtures: codec, type mapper and mediator isolation."""

from collections.abc import AsyncIterator, Iterator
from logging import getLogger
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.rabbitmq import RabbitMqContainer
from testcontainers.core.container import DockerContainer

from platform_core.mediator import reset_mediator_registry
from platform_core.messages import MessageEnvelopeFactory
from platform_core.type_mapper import TypeMapper
from platform_messaging.options import MessagingOptions, RabbitMqOptions
from platform_messaging.outbox import MessagingSchema
from platform_messaging.wire import WireCodec
from platform_serialization.serializers import JsonSerializer

logger = getLogger(__name__)


@pytest.fixture(autouse=True)
def clean_mediator_registry() -> Iterator[None]:
    """mediatr keeps handlers in process-wide dictionaries; isolate every test from the rest."""
    reset_mediator_registry()
    yield
    reset_mediator_registry()


@pytest.fixture
def type_mapper() -> TypeMapper:
    return TypeMapper()


@pytest.fixture
def codec(type_mapper: TypeMapper) -> WireCodec:
    return WireCodec(JsonSerializer(), type_mapper)


@pytest.fixture
def envelope_factory(type_mapper: TypeMapper) -> MessageEnvelopeFactory:
    return MessageEnvelopeFactory(type_mapper)


@pytest.fixture
def rabbit_options() -> RabbitMqOptions:
    return RabbitMqOptions(host="localhost", password="guest")  # noqa: S106 - local test broker


@pytest.fixture
def messaging_options() -> MessagingOptions:
    return MessagingOptions()


@pytest.fixture
def schema(messaging_options: MessagingOptions) -> MessagingSchema:
    return MessagingSchema(messaging_options)


@pytest.fixture
async def inbox_session(tmp_path: Path, schema: MessagingSchema) -> AsyncIterator[AsyncSession]:
    """A SQLite session holding only the inbox table; the outbox tables need PostgreSQL."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'inbox.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(schema.inbox_table.create)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
    await engine.dispose()


def _remove_container(container: DockerContainer) -> None:
    """Force-stops the container and deletes its volumes. Runs on startup failure and teardown."""
    try:
        container.stop(force=True, delete_volume=True)
    except Exception as error:  # noqa: BLE001 - removal is best effort; Ryuk is the backstop
        logger.warning("Could not remove test container: %s", error)


@pytest.fixture(scope="session")
def rabbit_url() -> Iterator[str]:
    """One RabbitMQ container per test run; skips the test when Docker is unavailable."""
    container = RabbitMqContainer("rabbitmq:3.13-alpine")
    try:
        container.start()
    except Exception as error:  # noqa: BLE001 - any startup failure means no usable Docker
        _remove_container(container)
        pytest.skip(f"Docker is not available: {error}")
    try:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(5672)
        yield f"amqp://guest:guest@{host}:{port}/"
    finally:
        _remove_container(container)


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """One PostgreSQL container per test run; skips the test when Docker is unavailable."""
    container = PostgresContainer("postgres:17-alpine", driver="asyncpg")
    try:
        container.start()
    except Exception as error:  # noqa: BLE001 - any startup failure means no usable Docker
        _remove_container(container)
        pytest.skip(f"Docker is not available: {error}")
    try:
        yield container.get_connection_url()
    finally:
        _remove_container(container)
