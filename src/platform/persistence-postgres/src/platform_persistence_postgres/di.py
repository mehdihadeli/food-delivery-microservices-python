"""Dishka provider wiring engine, session, unit of work and the transaction behavior."""

from collections.abc import AsyncIterator

from dishka import AnyOf, Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from platform_abstractions.events import (
    AggregatesDomainEventsRequestStorage,
    DomainEventPublisher,
)
from platform_abstractions.persistence import UnitOfWork
from platform_persistence_postgres.connection import ConnectionFactory
from platform_persistence_postgres.engine import create_engine, create_session_factory
from platform_persistence_postgres.interceptors import (
    DOMAIN_EVENTS_STORAGE_KEY,
    InterceptorOptions,
)
from platform_persistence_postgres.options import PostgresOptions
from platform_persistence_postgres.transaction_behavior import TransactionBehavior
from platform_persistence_postgres.unit_of_work import SqlAlchemyUnitOfWork


class PostgresProvider(Provider):
    """Registers the database services.

    The engine and session factory are application-wide; sessions, the unit of work and the
    connection factory live for one request. The request-scoped domain-event storage and a
    `DomainEventPublisher` must come from `CoreProvider` and your own provider.

    Args:
        options: Settings; read from the environment (`POSTGRES_*`) when omitted.
        interceptors: Audit user, clock and id generation used by every session.
    """

    def __init__(
        self,
        *,
        options: PostgresOptions | None = None,
        interceptors: InterceptorOptions | None = None,
    ) -> None:
        super().__init__()
        self._options = options
        self._interceptors = interceptors

    @provide(scope=Scope.APP)
    def postgres_options(self) -> PostgresOptions:
        return self._options or PostgresOptions()

    @provide(scope=Scope.APP)
    async def engine(self, options: PostgresOptions) -> AsyncIterator[AsyncEngine]:
        engine = create_engine(options)
        yield engine
        await engine.dispose()

    @provide(scope=Scope.APP)
    def session_factory(self, engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
        return create_session_factory(engine, self._interceptors)

    @provide(scope=Scope.REQUEST)
    async def session(
        self,
        factory: async_sessionmaker[AsyncSession],
        storage: AggregatesDomainEventsRequestStorage,
    ) -> AsyncIterator[AsyncSession]:
        async with factory(info={DOMAIN_EVENTS_STORAGE_KEY: storage}) as session:
            yield session

    @provide(scope=Scope.REQUEST)
    def unit_of_work(
        self,
        session: AsyncSession,
        storage: AggregatesDomainEventsRequestStorage,
        publisher: DomainEventPublisher,
        options: PostgresOptions,
    ) -> AnyOf[SqlAlchemyUnitOfWork, UnitOfWork]:
        return SqlAlchemyUnitOfWork(
            session,
            storage,
            publisher,
            retry_attempts=options.retry_attempts,
            retry_max_delay_seconds=options.retry_max_delay_seconds,
        )

    @provide(scope=Scope.REQUEST)
    async def connection_factory(self, engine: AsyncEngine) -> AsyncIterator[ConnectionFactory]:
        factory = ConnectionFactory(engine)
        yield factory
        await factory.close()

    @provide(scope=Scope.REQUEST)
    def transaction_behavior(self, unit_of_work: UnitOfWork) -> TransactionBehavior:
        return TransactionBehavior(unit_of_work)
