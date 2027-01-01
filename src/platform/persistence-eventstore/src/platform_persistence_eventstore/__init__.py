"""Event store abstraction with in-memory and KurrentDB (EventStoreDB) implementations."""

from platform_persistence_eventstore.aggregate_store import EventStoreAggregateStore
from platform_persistence_eventstore.checkpoints import (
    CHECKPOINT_EVENT_TYPE,
    InMemoryCheckpointRepository,
    KurrentCheckpointRepository,
    checkpoint_stream_name,
)
from platform_persistence_eventstore.client import connect_client, enable_tracing
from platform_persistence_eventstore.codec import EventCodec
from platform_persistence_eventstore.di import EventStoreProvider
from platform_persistence_eventstore.errors import WrongExpectedVersionException
from platform_persistence_eventstore.event_store import KurrentEventStore
from platform_persistence_eventstore.health import KurrentPinger
from platform_persistence_eventstore.in_memory import InMemoryEventStore
from platform_persistence_eventstore.options import EventStoreOptions, EventStoreSubscriptionOptions
from platform_persistence_eventstore.projections import (
    DefaultReadProjectionPublisher,
    ReadProjectionBase,
    projects,
    static_projections,
)
from platform_persistence_eventstore.stream_name import StreamName
from platform_persistence_eventstore.subscription import (
    AllEventsSource,
    EventStoreSubscriptionToAll,
    InternalEventBusScope,
)

__all__ = [
    "CHECKPOINT_EVENT_TYPE",
    "AllEventsSource",
    "DefaultReadProjectionPublisher",
    "EventCodec",
    "EventStoreAggregateStore",
    "EventStoreOptions",
    "EventStoreProvider",
    "EventStoreSubscriptionOptions",
    "EventStoreSubscriptionToAll",
    "InMemoryCheckpointRepository",
    "InMemoryEventStore",
    "InternalEventBusScope",
    "KurrentCheckpointRepository",
    "KurrentEventStore",
    "KurrentPinger",
    "ReadProjectionBase",
    "StreamName",
    "WrongExpectedVersionException",
    "checkpoint_stream_name",
    "connect_client",
    "enable_tracing",
    "projects",
    "static_projections",
]
