"""Dishka provider wiring client, database, context, unit of work and the transaction behavior."""

from collections.abc import AsyncIterator
from typing import Any

from dishka import AnyOf, Provider, Scope, provide
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from platform_abstractions.events import (
    AggregatesDomainEventsRequestStorage,
    DomainEventPublisher,
)
from platform_abstractions.persistence import UnitOfWork
from platform_persistence_mongo.client import create_client, get_database
from platform_persistence_mongo.context import MongoDbContext, TransactionSupport
from platform_persistence_mongo.options import MongoOptions
from platform_persistence_mongo.transaction_behavior import MongoTransactionBehavior
from platform_persistence_mongo.unit_of_work import MongoUnitOfWork


class MongoProvider(Provider):
    """Registers the MongoDB services.

    The client, database and transaction probe are application-wide; the context, unit of work
    and behavior live for one request. The request-scoped domain-event storage and a
    `DomainEventPublisher` must come from `CoreProvider` and your own provider.

    Args:
        options: Settings; read from the environment (`MONGO_*`) when omitted.
    """

    def __init__(self, *, options: MongoOptions | None = None) -> None:
        super().__init__()
        self._options = options

    @provide(scope=Scope.APP)
    def mongo_options(self) -> MongoOptions:
        return self._options or MongoOptions()

    @provide(scope=Scope.APP)
    async def client(
        self, options: MongoOptions
    ) -> AsyncIterator[AsyncMongoClient[dict[str, Any]]]:
        client = create_client(options)
        yield client
        await client.close()

    @provide(scope=Scope.APP)
    def database(
        self, client: AsyncMongoClient[dict[str, Any]], options: MongoOptions
    ) -> AsyncDatabase[dict[str, Any]]:
        return get_database(client, options)

    @provide(scope=Scope.APP)
    def transaction_support(self) -> TransactionSupport:
        return TransactionSupport()

    @provide(scope=Scope.REQUEST)
    def context(
        self,
        client: AsyncMongoClient[dict[str, Any]],
        database: AsyncDatabase[dict[str, Any]],
        transaction_support: TransactionSupport,
    ) -> MongoDbContext:
        return MongoDbContext(client, database, transaction_support)

    @provide(scope=Scope.REQUEST)
    def unit_of_work(
        self,
        context: MongoDbContext,
        storage: AggregatesDomainEventsRequestStorage,
        publisher: DomainEventPublisher,
    ) -> AnyOf[MongoUnitOfWork, UnitOfWork]:
        return MongoUnitOfWork(context, storage, publisher)

    @provide(scope=Scope.REQUEST)
    def transaction_behavior(self, unit_of_work: UnitOfWork) -> MongoTransactionBehavior:
        return MongoTransactionBehavior(unit_of_work)
