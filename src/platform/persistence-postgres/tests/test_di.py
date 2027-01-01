from pathlib import Path
from unittest.mock import AsyncMock

from dishka import Provider, Scope, make_async_container
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from platform_abstractions.events import (
    AggregatesDomainEventsRequestStorage,
    DomainEventPublisher,
)
from platform_abstractions.persistence import UnitOfWork
from platform_core.di import CoreProvider
from platform_persistence_postgres.connection import ConnectionFactory
from platform_persistence_postgres.di import PostgresProvider
from platform_persistence_postgres.interceptors import DOMAIN_EVENTS_STORAGE_KEY
from platform_persistence_postgres.options import PostgresOptions
from platform_persistence_postgres.transaction_behavior import TransactionBehavior
from platform_persistence_postgres.unit_of_work import SqlAlchemyUnitOfWork


async def should_wire_request_scoped_services_when_container_is_built(tmp_path: Path) -> None:
    publisher = AsyncMock(spec=DomainEventPublisher)
    host = Provider(scope=Scope.REQUEST)
    host.provide(lambda: publisher, provides=DomainEventPublisher)
    options = PostgresOptions(
        connection_string=f"sqlite+aiosqlite:///{tmp_path / 'di.db'}", retry_attempts=2
    )
    container = make_async_container(CoreProvider(), PostgresProvider(options=options), host)

    async with container() as request:
        session = await request.get(AsyncSession)
        unit_of_work = await request.get(UnitOfWork)
        concrete = await request.get(SqlAlchemyUnitOfWork)
        storage = await request.get(AggregatesDomainEventsRequestStorage)
        behavior = await request.get(TransactionBehavior)
        connections = await request.get(ConnectionFactory)

        assert unit_of_work is concrete
        assert concrete.session is session
        assert session.sync_session.info[DOMAIN_EVENTS_STORAGE_KEY] is storage
        assert isinstance(behavior, TransactionBehavior)
        assert isinstance(connections, ConnectionFactory)
    engine = await container.get(AsyncEngine)
    assert engine.dialect.name == "sqlite"
    await container.close()


async def should_share_engine_between_requests_when_container_lives_on(tmp_path: Path) -> None:
    host = Provider(scope=Scope.REQUEST)
    host.provide(lambda: AsyncMock(spec=DomainEventPublisher), provides=DomainEventPublisher)
    options = PostgresOptions(connection_string=f"sqlite+aiosqlite:///{tmp_path / 'di.db'}")
    container = make_async_container(CoreProvider(), PostgresProvider(options=options), host)

    async with container() as first:
        first_session = await first.get(AsyncSession)
    async with container() as second:
        second_session = await second.get(AsyncSession)

    assert first_session is not second_session
    assert await container.get(AsyncEngine) is await container.get(AsyncEngine)
    await container.close()
