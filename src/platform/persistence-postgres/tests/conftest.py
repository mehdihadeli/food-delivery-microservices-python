"""Shared fixtures: an SQLite database with the platform interceptors, fakes for publishing."""

from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from itertools import count
from logging import getLogger
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from persistence_base import PersistenceTestBase
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer

from platform_abstractions.events import DomainEventPublisher
from platform_core.domain_events import AggregatesDomainEventsStorage
from platform_core.mediator import reset_mediator_registry
from platform_persistence_postgres.engine import create_session_factory
from platform_persistence_postgres.interceptors import (
    DOMAIN_EVENTS_STORAGE_KEY,
    InterceptorOptions,
)
from platform_persistence_postgres.unit_of_work import SqlAlchemyUnitOfWork

NOW = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)

logger = getLogger(__name__)


@pytest.fixture(autouse=True)
def clean_mediator_registry() -> Iterator[None]:
    reset_mediator_registry()
    yield
    reset_mediator_registry()


@pytest.fixture
def current_user() -> dict[str, str | None]:
    """The identity the audit interceptor stamps; tests change `current_user["value"]`."""
    return {"value": "alice"}


@pytest.fixture
def publisher() -> AsyncMock:
    """Stands in for the `DomainEventPublisher`; set `publish_many.side_effect` to fail it."""
    return AsyncMock(spec=DomainEventPublisher)


@pytest.fixture
def storage() -> AggregatesDomainEventsStorage:
    return AggregatesDomainEventsStorage()


@pytest.fixture
async def engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    """A file database, so two sessions get two connections like on a real server."""
    database = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    # SQLite has no schemas. Create only schema-less tables from the persistence test metadata.
    metadata = PersistenceTestBase.metadata
    schemaless_tables = [table for table in metadata.sorted_tables if table.schema is None]
    async with database.begin() as connection:
        await connection.run_sync(metadata.create_all, tables=schemaless_tables)
    yield database
    await database.dispose()


@pytest.fixture
def session_factory(
    engine: AsyncEngine, current_user: dict[str, str | None]
) -> async_sessionmaker[AsyncSession]:
    ids = count(1000)
    return create_session_factory(
        engine,
        InterceptorOptions(
            current_user=lambda: current_user["value"],
            clock=lambda: NOW,
            id_generator=lambda: next(ids),
        ),
    )


@pytest.fixture
async def session(
    session_factory: async_sessionmaker[AsyncSession],
    storage: AggregatesDomainEventsStorage,
) -> AsyncIterator[AsyncSession]:
    async with session_factory(info={DOMAIN_EVENTS_STORAGE_KEY: storage}) as opened:
        yield opened


@pytest.fixture
def unit_of_work(
    session: AsyncSession,
    storage: AggregatesDomainEventsStorage,
    publisher: AsyncMock,
) -> SqlAlchemyUnitOfWork:
    return SqlAlchemyUnitOfWork(
        session, storage, publisher, retry_attempts=3, retry_max_delay_seconds=0.01
    )


def _remove_container(container: DockerContainer) -> None:
    """Force-stops the container and deletes its volumes. Runs on startup failure and teardown."""
    try:
        container.stop(force=True, delete_volume=True)
    except Exception as error:  # noqa: BLE001 - removal is best effort; Ryuk is the backstop
        logger.warning("Could not remove PostgreSQL test container: %s", error)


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
