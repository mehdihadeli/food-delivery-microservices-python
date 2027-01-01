"""Appends and reads events in memory, rejects a stale append, and stores a checkpoint."""

import asyncio
from dataclasses import dataclass
from logging import getLogger
from typing import TYPE_CHECKING, cast
from uuid import uuid4

from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_abstractions.persistence import ExpectedStreamVersion
from platform_core.type_mapper import default_type_mapper
from platform_persistence_eventstore import (
    InMemoryCheckpointRepository,
    InMemoryEventStore,
    WrongExpectedVersionException,
)
from platform_persistence_eventstore.client import connect_client
from platform_persistence_eventstore.event_store import KurrentEventStore
from platform_persistence_eventstore.options import EventStoreOptions

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from kurrentdbclient import RecordedEvent

logger = getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OrderPlaced:
    order_id: str
    restaurant_id: str


@dataclass(frozen=True, slots=True)
class OrderDelivered:
    order_id: str


def _envelope[TEvent](data: TEvent) -> StreamEventEnvelope[TEvent]:
    return StreamEventEnvelope(
        data=data,
        metadata=StreamEventMetadata(event_id=str(uuid4()), stream_position=0),
    )


async def _run() -> None:
    default_type_mapper.register_all([OrderPlaced, OrderDelivered])
    store = InMemoryEventStore()
    stream_id = "order-1001"

    placed = await store.append_events(
        stream_id,
        [_envelope(OrderPlaced(order_id="1001", restaurant_id="pizza-palace"))],
        ExpectedStreamVersion.NO_STREAM,
    )
    await store.append_events(
        stream_id,
        [_envelope(OrderDelivered(order_id="1001"))],
        ExpectedStreamVersion.exact(placed.next_expected_version),
    )

    for event in await store.get_stream_events(stream_id):
        print(  # noqa: T201
            f"stream event: {type(event.data).__name__} position={event.metadata.stream_position}"
        )

    try:
        await store.append_events(
            stream_id,
            [_envelope(OrderDelivered(order_id="1001"))],
            ExpectedStreamVersion.NO_STREAM,
        )
    except WrongExpectedVersionException as error:
        logger.info("Stale append rejected: %s", error)
        print("stale append rejected: optimistic concurrency held")  # noqa: T201

    subscription = cast("AsyncGenerator[RecordedEvent]", store.subscribe_all())
    first = await anext(subscription)
    await subscription.aclose()
    print(f"all-stream first event: type={first.type} stream={first.stream_name}")  # noqa: T201

    checkpoints = InMemoryCheckpointRepository()
    await checkpoints.store("order-projection", first.commit_position)
    print(f"checkpoint loaded: {await checkpoints.load('order-projection')}")  # noqa: T201


def run_demo() -> None:
    asyncio.run(_run())


async def _run_live() -> None:
    default_type_mapper.register_all([OrderPlaced, OrderDelivered])
    client = await connect_client(EventStoreOptions())
    try:
        store = KurrentEventStore(client)
        order_id = uuid4().hex
        stream_id = f"platform-sample-order-{order_id}"
        events = [
            OrderPlaced(order_id=order_id, restaurant_id="pizza-palace"),
            OrderDelivered(order_id),
        ]
        await store.append_events(
            stream_id, [_envelope(event) for event in events], ExpectedStreamVersion.NO_STREAM
        )
        recorded = await store.get_stream_events(stream_id)
        if [event.data for event in recorded] != events:
            message = "EventStore did not return the stored order events"
            raise RuntimeError(message)
        print(f"eventstore: verified order events in {stream_id}")  # noqa: T201
    finally:
        await client.close()


def run_live() -> None:
    asyncio.run(_run_live())
