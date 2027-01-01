"""Background subscription to the `$all` stream that feeds the internal bus and projections."""

import asyncio
import contextlib
import random
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from logging import getLogger
from types import TracebackType
from typing import Protocol, Self

from kurrentdbclient import RecordedEvent

from platform_abstractions.events import InternalEventBus
from platform_abstractions.persistence import (
    ReadProjectionPublisher,
    SubscriptionCheckpointRepository,
)
from platform_persistence_eventstore.checkpoints import CHECKPOINT_EVENT_TYPE
from platform_persistence_eventstore.codec import EventCodec
from platform_persistence_eventstore.options import EventStoreSubscriptionOptions
from platform_serialization.errors import SerializationException

logger = getLogger(__name__)

InternalEventBusScope = Callable[[], AbstractAsyncContextManager[InternalEventBus]]
"""Opens a scope (for example a DI request scope) that yields the bus to publish through."""


class AllEventsSource(Protocol):
    """Anything that can stream the whole event log, such as `KurrentEventStore`."""

    def subscribe_all(
        self, *, after_position: int | None = None, resolve_links: bool = False
    ) -> AsyncIterator[RecordedEvent]: ...


class EventStoreSubscriptionToAll:
    """Replays and follows the whole event log, handing each event to the bus and projections.

    Delivery is at least once: the checkpoint advances only after both consumers succeeded, and a
    failure drops the subscription, which restarts from the last checkpoint after a pause.

    Use as an async context manager (for example in a FastAPI lifespan), or call `start()` and
    `stop()`.
    """

    def __init__(  # noqa: PLR0913 - collaborators are all required to run the pipeline
        self,
        *,
        source: AllEventsSource,
        codec: EventCodec,
        checkpoints: SubscriptionCheckpointRepository,
        bus_scope: InternalEventBusScope,
        projection_publisher: ReadProjectionPublisher,
        options: EventStoreSubscriptionOptions | None = None,
    ) -> None:
        self._source = source
        self._codec = codec
        self._checkpoints = checkpoints
        self._bus_scope = bus_scope
        self._projection_publisher = projection_publisher
        self._options = options or EventStoreSubscriptionOptions()
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Self:
        self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.stop()

    def start(self) -> None:
        """Starts consuming in the background; calling it twice has no effect."""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(
                self.run(), name=f"eventstore-subscription-{self._options.subscription_id}"
            )

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def run(self) -> None:
        """Consumes until cancelled, resubscribing after any failure."""
        subscription_id = self._options.subscription_id
        while True:
            try:
                await self._consume()
                logger.warning("Subscription to all '%s' ended; resubscribing", subscription_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Subscription to all '%s' dropped", subscription_id)
            # Jitter keeps several instances from reconnecting in lockstep.
            base = self._options.resubscribe_delay_seconds
            await asyncio.sleep(base + random.uniform(0, base))  # noqa: S311 - not security related

    async def _consume(self) -> None:
        subscription_id = self._options.subscription_id
        checkpoint = await self._checkpoints.load(subscription_id)
        logger.info("Subscription to all '%s' starting after %s", subscription_id, checkpoint)
        events = self._source.subscribe_all(
            after_position=checkpoint, resolve_links=self._options.resolve_link_tos
        )
        async for recorded in events:
            await self.handle(recorded)

    async def handle(self, recorded: RecordedEvent) -> None:
        """Processes one event and records it as done. Raises when a consumer fails."""
        if not recorded.data:
            logger.info("Event %s has no data; skipping", recorded.id)
        elif recorded.type == CHECKPOINT_EVENT_TYPE:
            logger.debug("Checkpoint event %s; skipping", recorded.id)
        else:
            await self._dispatch(recorded)
        await self._checkpoints.store(self._options.subscription_id, recorded.commit_position)

    async def _dispatch(self, recorded: RecordedEvent) -> None:
        try:
            envelope = self._codec.decode(recorded)
        except SerializationException:
            # Normal when modules share a database: other modules' events are not ours to read.
            logger.warning("Cannot deserialize event %s of type '%s'", recorded.id, recorded.type)
            if not self._options.ignore_deserialization_errors:
                raise
            return
        async with self._bus_scope() as bus:
            await bus.publish(envelope)
        await self._projection_publisher.publish(envelope)
