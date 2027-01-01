"""Loads and saves event-sourced aggregates through an `EventStore`."""

from typing import Any

from platform_abstractions.domain import EventSourcedAggregate
from platform_abstractions.events import AggregatesDomainEventsRequestStorage
from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_abstractions.persistence import AppendResult, EventStore, ExpectedStreamVersion
from platform_core.domain.aggregate import create_aggregate
from platform_core.exceptions import NotFoundException
from platform_persistence_eventstore.stream_name import StreamName


class EventStoreAggregateStore:
    """Rebuilds aggregates by folding their stream and appends their uncommitted events.

    After a successful append the aggregate's queued events move to the request's domain-event
    storage, so they are published once the surrounding unit of work commits.

    Loaded aggregates are created without calling `__init__`, so give their state class-level
    defaults rather than setting it in the constructor.
    """

    def __init__(
        self, event_store: EventStore, storage: AggregatesDomainEventsRequestStorage
    ) -> None:
        self._event_store = event_store
        self._storage = storage

    async def get[TAggregate: EventSourcedAggregate[Any]](
        self, aggregate_type: type[TAggregate], aggregate_id: object
    ) -> TAggregate | None:
        stream = StreamName.for_aggregate(aggregate_type, aggregate_id)
        try:
            envelopes = await self._event_store.get_stream_events(stream.value)
        except NotFoundException:
            return None
        aggregate = create_aggregate(aggregate_type)
        for envelope in envelopes:
            aggregate.fold(envelope.data)
        return aggregate

    async def store(
        self,
        aggregate: EventSourcedAggregate[Any],
        expected_version: ExpectedStreamVersion | None = None,
    ) -> AppendResult:
        stream = StreamName.for_aggregate(type(aggregate), aggregate.id)
        version = expected_version or ExpectedStreamVersion(aggregate.original_version)
        events = aggregate.get_uncommitted_domain_events()
        envelopes: list[StreamEventEnvelope[object]] = [
            StreamEventEnvelope(
                data=event,
                metadata=StreamEventMetadata(
                    event_id=str(event.event_id),
                    stream_position=event.aggregate_sequence_number,
                ),
            )
            for event in events
        ]
        result = await self._event_store.append_events(stream.value, envelopes, version)
        self._storage.add_events_from_aggregate(aggregate)
        return result

    async def exists(
        self, aggregate_type: type[EventSourcedAggregate[Any]], aggregate_id: object
    ) -> bool:
        stream = StreamName.for_aggregate(aggregate_type, aggregate_id)
        return await self._event_store.stream_exists(stream.value)
