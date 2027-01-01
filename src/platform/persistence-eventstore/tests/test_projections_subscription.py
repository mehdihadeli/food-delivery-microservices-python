"""Projections, checkpoints and the `$all` subscription worker."""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
from kurrentdbclient import RecordedEvent

from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_core.events import DomainEventBase
from platform_core.type_mapper import default_type_mapper
from platform_persistence_eventstore.checkpoints import (
    CHECKPOINT_EVENT_TYPE,
    InMemoryCheckpointRepository,
    checkpoint_stream_name,
)
from platform_persistence_eventstore.codec import EventCodec
from platform_persistence_eventstore.in_memory import InMemoryEventStore
from platform_persistence_eventstore.options import EventStoreSubscriptionOptions
from platform_persistence_eventstore.projections import (
    DefaultReadProjectionPublisher,
    ReadProjectionBase,
    projects,
    static_projections,
)
from platform_persistence_eventstore.subscription import EventStoreSubscriptionToAll
from platform_serialization.errors import SerializationException


@dataclass(frozen=True, kw_only=True)
class Ping(DomainEventBase):
    value: int


@dataclass(frozen=True, kw_only=True)
class SpecialPing(Ping):
    pass


@dataclass(frozen=True, kw_only=True)
class Unrelated(DomainEventBase):
    pass


default_type_mapper.register_all([Ping, SpecialPing, Unrelated])


def envelope_of(event: object, position: int = 0) -> StreamEventEnvelope[object]:
    return StreamEventEnvelope(
        data=event, metadata=StreamEventMetadata(event_id="e", stream_position=position)
    )


def ping_envelope(value: int) -> StreamEventEnvelope[object]:
    return envelope_of(Ping(value=value))


class PingProjection(ReadProjectionBase):
    def __init__(self) -> None:
        self.pings: list[int] = []
        self.specials: list[int] = []

    @projects(SpecialPing)
    async def on_special(self, event: SpecialPing) -> None:
        self.specials.append(event.value)

    @projects(Ping)
    async def on_ping(self, event: Ping) -> None:
        self.pings.append(event.value)


class RecordingBus:
    def __init__(self, *, fail_first: bool = False) -> None:
        self.published: list[StreamEventEnvelope[Ping]] = []
        self.attempts = 0
        self._fail_first = fail_first

    def values(self) -> list[int]:
        return [envelope.data.value for envelope in self.published]

    async def publish(self, event: StreamEventEnvelope[Ping]) -> None:
        self.attempts += 1
        if self._fail_first and self.attempts == 1:
            message = "handler failed"
            raise RuntimeError(message)
        self.published.append(event)

    async def publish_many(self, events: Any) -> None:
        for event in events:
            await self.publish(event)

    def scope(self) -> Callable[[], Any]:
        @asynccontextmanager
        async def open_scope() -> AsyncGenerator[RecordingBus]:
            yield self

        return open_scope


class RecordingProjectionPublisher:
    def __init__(self) -> None:
        self.envelopes: list[StreamEventEnvelope[object]] = []

    async def publish(self, envelope: StreamEventEnvelope[object]) -> None:
        self.envelopes.append(envelope)


def make_subscription(
    store: InMemoryEventStore,
    bus: RecordingBus,
    *,
    checkpoints: InMemoryCheckpointRepository | None = None,
    publisher: RecordingProjectionPublisher | None = None,
    options: EventStoreSubscriptionOptions | None = None,
) -> EventStoreSubscriptionToAll:
    return EventStoreSubscriptionToAll(
        source=store,
        codec=EventCodec(),
        checkpoints=checkpoints or InMemoryCheckpointRepository(),
        bus_scope=bus.scope(),
        projection_publisher=publisher or RecordingProjectionPublisher(),
        options=options or EventStoreSubscriptionOptions(resubscribe_delay_seconds=0),
    )


async def wait_until(condition: Callable[[], bool], limit: float = 2.0) -> None:
    async with asyncio.timeout(limit):
        while not condition():  # noqa: ASYNC110 - polls state owned by another task
            await asyncio.sleep(0.005)


def raw_event(*, event_type: str, data: bytes, position: int = 7) -> RecordedEvent:
    return RecordedEvent(
        type=event_type,
        data=data,
        metadata=b"",
        content_type="application/json",
        id=Ping(value=0).event_id,
        stream_name="s-1",
        stream_position=0,
        commit_position=position,
        prepare_position=position,
        recorded_at=datetime.now(UTC),
    )


async def should_dispatch_to_the_matching_handler_when_projecting() -> None:
    projection = PingProjection()

    await projection.project(ping_envelope(1))

    assert projection.pings == [1]
    assert projection.specials == []


async def should_prefer_the_most_specific_handler_when_the_event_has_a_base_type() -> None:
    projection = PingProjection()

    await projection.project(envelope_of(SpecialPing(value=2)))

    assert projection.specials == [2]
    assert projection.pings == []


async def should_ignore_events_without_a_handler_when_projecting() -> None:
    projection = PingProjection()

    await projection.project(envelope_of(Unrelated()))

    assert projection.pings == projection.specials == []


async def should_give_each_event_to_every_projection_when_publishing() -> None:
    first, second = PingProjection(), PingProjection()
    publisher = DefaultReadProjectionPublisher(static_projections([first, second]))

    await publisher.publish(ping_envelope(5))

    assert first.pings == second.pings == [5]


async def should_open_one_scope_per_event_when_publishing() -> None:
    opened = 0

    @asynccontextmanager
    async def scope() -> AsyncGenerator[list[PingProjection]]:
        nonlocal opened
        opened += 1
        yield [PingProjection()]

    publisher = DefaultReadProjectionPublisher(scope)

    await publisher.publish(ping_envelope(1))
    await publisher.publish(ping_envelope(2))

    assert opened == 2


async def should_remember_positions_per_subscription_when_checkpointing_in_memory() -> None:
    checkpoints = InMemoryCheckpointRepository()
    assert await checkpoints.load("a") is None

    await checkpoints.store("a", 4)
    await checkpoints.store("b", 9)

    assert await checkpoints.load("a") == 4
    assert await checkpoints.load("b") == 9


def should_name_the_checkpoint_stream_after_the_subscription() -> None:
    assert checkpoint_stream_name("orders") == "checkpoint_orders"


async def should_publish_each_event_and_store_the_checkpoint_when_events_arrive(
    store: InMemoryEventStore,
) -> None:
    bus, publisher = RecordingBus(), RecordingProjectionPublisher()
    checkpoints = InMemoryCheckpointRepository()
    subscription = make_subscription(store, bus, checkpoints=checkpoints, publisher=publisher)
    await store.append_events("s-1", [ping_envelope(1), ping_envelope(2)])

    async with subscription:
        await wait_until(lambda: len(bus.published) == 2)
        await wait_until(lambda: len(publisher.envelopes) == 2)

    assert bus.values() == [1, 2]
    assert await checkpoints.load("default") == 1


async def should_resume_after_the_checkpoint_when_a_new_subscription_starts(
    store: InMemoryEventStore,
) -> None:
    checkpoints = InMemoryCheckpointRepository()
    await checkpoints.store("default", 1)
    bus = RecordingBus()
    await store.append_events("s-1", [ping_envelope(1), ping_envelope(2), ping_envelope(3)])

    async with make_subscription(store, bus, checkpoints=checkpoints):
        await wait_until(lambda: len(bus.published) == 1)

    assert bus.values() == [3]


async def should_skip_checkpoint_and_empty_events_when_handling_them(
    store: InMemoryEventStore,
) -> None:
    bus = RecordingBus()
    checkpoints = InMemoryCheckpointRepository()
    subscription = make_subscription(store, bus, checkpoints=checkpoints)

    await subscription.handle(raw_event(event_type=CHECKPOINT_EVENT_TYPE, data=b"{}", position=3))
    await subscription.handle(raw_event(event_type="x", data=b"", position=4))

    assert bus.published == []
    assert await checkpoints.load("default") == 4


async def should_skip_undecodable_events_when_errors_are_ignored(
    store: InMemoryEventStore,
) -> None:
    bus = RecordingBus()
    checkpoints = InMemoryCheckpointRepository()
    subscription = make_subscription(store, bus, checkpoints=checkpoints)

    await subscription.handle(raw_event(event_type="unknown.Type", data=b"{}", position=5))

    assert bus.published == []
    assert await checkpoints.load("default") == 5


async def should_raise_when_undecodable_events_are_not_ignored(
    store: InMemoryEventStore,
) -> None:
    options = EventStoreSubscriptionOptions(ignore_deserialization_errors=False)
    checkpoints = InMemoryCheckpointRepository()
    subscription = make_subscription(
        store, RecordingBus(), checkpoints=checkpoints, options=options
    )

    with pytest.raises(SerializationException):
        await subscription.handle(raw_event(event_type="unknown.Type", data=b"{}", position=5))
    assert await checkpoints.load("default") is None


async def should_redeliver_the_event_when_a_handler_fails_once(
    store: InMemoryEventStore,
) -> None:
    bus = RecordingBus(fail_first=True)
    checkpoints = InMemoryCheckpointRepository()
    await store.append_events("s-1", [ping_envelope(1)])

    async with make_subscription(store, bus, checkpoints=checkpoints):
        await wait_until(lambda: len(bus.published) == 1)

    assert bus.attempts == 2
    assert await checkpoints.load("default") == 0


async def should_use_the_subscription_id_for_checkpoints_when_one_is_configured(
    store: InMemoryEventStore,
) -> None:
    bus = RecordingBus()
    checkpoints = InMemoryCheckpointRepository()
    options = EventStoreSubscriptionOptions(subscription_id="orders", resubscribe_delay_seconds=0)
    await store.append_events("s-1", [ping_envelope(1)])

    async with make_subscription(store, bus, checkpoints=checkpoints, options=options):
        await wait_until(lambda: len(bus.published) == 1)

    assert await checkpoints.load("orders") == 0
    assert await checkpoints.load("default") is None


async def should_stop_cleanly_when_stop_is_called_twice(store: InMemoryEventStore) -> None:
    subscription = make_subscription(store, RecordingBus())

    subscription.start()
    subscription.start()
    await subscription.stop()
    await subscription.stop()
