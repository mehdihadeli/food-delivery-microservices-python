"""Dishka provider wiring the client, event store, checkpoints, aggregate store and subscription."""

from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from contextlib import asynccontextmanager

from dishka import AnyOf, AsyncContainer, Provider, Scope, provide
from kurrentdbclient import AsyncKurrentDBClient

from platform_abstractions.events import AggregatesDomainEventsRequestStorage, InternalEventBus
from platform_abstractions.persistence import (
    AggregateStore,
    EventStore,
    ReadProjection,
    ReadProjectionPublisher,
    SubscriptionCheckpointRepository,
)
from platform_core.type_mapper import TypeMapper
from platform_persistence_eventstore.aggregate_store import EventStoreAggregateStore
from platform_persistence_eventstore.checkpoints import (
    InMemoryCheckpointRepository,
    KurrentCheckpointRepository,
)
from platform_persistence_eventstore.client import connect_client
from platform_persistence_eventstore.codec import EventCodec
from platform_persistence_eventstore.event_store import KurrentEventStore
from platform_persistence_eventstore.options import EventStoreOptions
from platform_persistence_eventstore.projections import DefaultReadProjectionPublisher
from platform_persistence_eventstore.subscription import EventStoreSubscriptionToAll


class EventStoreProvider(Provider):
    """Registers the KurrentDB services.

    The client, event store, checkpoints and subscription are application-wide; the aggregate
    store lives for one request because it writes to the request's domain-event storage. Needs
    `CoreProvider` (type mapper, domain-event storage, internal bus).

    Args:
        options: Settings; read from the environment (`EVENT_STORE_*`) when omitted.
        projections: Read projection classes. Each is resolved from a fresh request scope for
            every event the subscription handles, so declare them in your own provider.
    """

    def __init__(
        self,
        *,
        options: EventStoreOptions | None = None,
        projections: Sequence[type[ReadProjection]] = (),
    ) -> None:
        super().__init__()
        self._options = options
        self._projections = tuple(projections)

    @provide(scope=Scope.APP)
    def eventstore_options(self) -> EventStoreOptions:
        return self._options or EventStoreOptions()

    @provide(scope=Scope.APP)
    async def client(self, options: EventStoreOptions) -> AsyncIterator[AsyncKurrentDBClient]:
        client = await connect_client(options)
        yield client
        await client.close()

    @provide(scope=Scope.APP)
    def codec(self, type_mapper: TypeMapper) -> EventCodec:
        return EventCodec(type_mapper=type_mapper)

    @provide(scope=Scope.APP)
    def event_store(
        self, client: AsyncKurrentDBClient, codec: EventCodec
    ) -> AnyOf[KurrentEventStore, EventStore]:
        return KurrentEventStore(client, codec)

    @provide(scope=Scope.APP)
    def checkpoints(
        self, client: AsyncKurrentDBClient, options: EventStoreOptions
    ) -> SubscriptionCheckpointRepository:
        if options.use_internal_checkpointing:
            return KurrentCheckpointRepository(client)
        return InMemoryCheckpointRepository()

    @provide(scope=Scope.APP)
    def projection_publisher(self, container: AsyncContainer) -> ReadProjectionPublisher:
        projection_types = self._projections

        @asynccontextmanager
        async def scope() -> AsyncGenerator[Sequence[ReadProjection]]:
            async with container() as request:
                yield [await request.get(projection) for projection in projection_types]

        return DefaultReadProjectionPublisher(scope)

    @provide(scope=Scope.APP)
    def subscription(  # noqa: PLR0913, PLR0917 - Dishka injects by parameter
        self,
        event_store: KurrentEventStore,
        codec: EventCodec,
        checkpoints: SubscriptionCheckpointRepository,
        projection_publisher: ReadProjectionPublisher,
        options: EventStoreOptions,
        container: AsyncContainer,
    ) -> EventStoreSubscriptionToAll:
        @asynccontextmanager
        async def bus_scope() -> AsyncGenerator[InternalEventBus]:
            async with container() as request:
                yield await request.get(InternalEventBus)

        return EventStoreSubscriptionToAll(
            source=event_store,
            codec=codec,
            checkpoints=checkpoints,
            bus_scope=bus_scope,
            projection_publisher=projection_publisher,
            options=options.subscription,
        )

    @provide(scope=Scope.REQUEST)
    def aggregate_store(
        self, event_store: EventStore, storage: AggregatesDomainEventsRequestStorage
    ) -> AggregateStore:
        return EventStoreAggregateStore(event_store, storage)
