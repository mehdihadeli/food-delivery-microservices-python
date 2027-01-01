"""In-memory event store for tests and local runs; behaves like KurrentDB, minus durability."""

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, datetime

from kurrentdbclient import RecordedEvent

from platform_abstractions.messages import StreamEventEnvelope
from platform_abstractions.persistence import AppendResult, ExpectedStreamVersion
from platform_core.exceptions import NotFoundException
from platform_persistence_eventstore.codec import EventCodec
from platform_persistence_eventstore.errors import WrongExpectedVersionException


class InMemoryEventStore:
    """Keeps serialized events per stream plus a global log, so decoding is exercised too.

    A stream's revision starts at -1 (no events). Commit positions are 0-based indexes into
    the global log, mirroring the `$all` stream.
    """

    def __init__(self, codec: EventCodec | None = None) -> None:
        self._codec = codec or EventCodec()
        self._streams: dict[str, list[RecordedEvent]] = {}
        self._global: list[RecordedEvent] = []
        self._appended = asyncio.Condition()

    async def stream_exists(self, stream_id: str) -> bool:
        return stream_id in self._streams

    async def get_stream_events(
        self, stream_id: str, from_version: int = 0, max_count: int | None = None
    ) -> Sequence[StreamEventEnvelope[object]]:
        stream = self._streams.get(stream_id)
        if stream is None:
            message = f"Stream '{stream_id}' was not found."
            raise NotFoundException(message)
        selected = stream[from_version:]
        if max_count is not None:
            selected = selected[:max_count]
        return [self._codec.decode(recorded) for recorded in selected]

    async def append_events(
        self,
        stream_id: str,
        events: Sequence[StreamEventEnvelope[object]],
        expected_version: ExpectedStreamVersion = ExpectedStreamVersion.ANY,
    ) -> AppendResult:
        stream = self._streams.get(stream_id)
        actual = len(stream) - 1 if stream is not None else None
        self._check_version(stream_id, expected_version, actual)
        stream = self._streams.setdefault(stream_id, [])
        for envelope in events:
            new_event = self._codec.encode(envelope)
            recorded = RecordedEvent(
                type=new_event.type,
                data=new_event.data,
                metadata=new_event.metadata,
                content_type=new_event.content_type,
                id=new_event.id,
                stream_name=stream_id,
                stream_position=len(stream),
                commit_position=len(self._global),
                prepare_position=len(self._global),
                recorded_at=datetime.now(UTC),
            )
            stream.append(recorded)
            self._global.append(recorded)
        if events:
            async with self._appended:
                self._appended.notify_all()
        return AppendResult(
            next_expected_version=len(stream) - 1,
            log_position=len(self._global) - 1 if self._global else None,
        )

    async def subscribe_all(
        self, *, after_position: int | None = None, resolve_links: bool = False
    ) -> AsyncIterator[RecordedEvent]:
        """Yields every event after `after_position`, then waits for new ones until cancelled."""
        del resolve_links  # there are no links in memory
        next_index = 0 if after_position is None else after_position + 1
        while True:
            while next_index < len(self._global):
                recorded = self._global[next_index]
                next_index += 1
                yield recorded
            async with self._appended:
                await self._appended.wait_for(self._has_event_from(next_index))

    def _has_event_from(self, index: int) -> Callable[[], bool]:
        return lambda: index < len(self._global)

    @staticmethod
    def _check_version(stream_id: str, expected: ExpectedStreamVersion, actual: int | None) -> None:
        if expected == ExpectedStreamVersion.ANY:
            return
        if expected == ExpectedStreamVersion.NO_STREAM:
            if actual is None:
                return
        elif actual == expected.value:
            return
        raise WrongExpectedVersionException(stream_id, expected.value, actual)
