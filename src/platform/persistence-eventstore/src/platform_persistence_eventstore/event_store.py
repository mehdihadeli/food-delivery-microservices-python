"""`EventStore` over a KurrentDB cluster."""

import sys
from collections.abc import AsyncIterator, Sequence

from kurrentdbclient import AsyncKurrentDBClient, RecordedEvent, StreamState
from kurrentdbclient.exceptions import NotFoundError, WrongCurrentVersionError

from platform_abstractions.messages import StreamEventEnvelope
from platform_abstractions.persistence import AppendResult, ExpectedStreamVersion
from platform_core.exceptions import NotFoundException
from platform_persistence_eventstore.codec import EventCodec
from platform_persistence_eventstore.errors import WrongExpectedVersionException


def _to_client_version(expected: ExpectedStreamVersion) -> int | StreamState:
    if expected == ExpectedStreamVersion.NO_STREAM:
        return StreamState.NO_STREAM
    if expected == ExpectedStreamVersion.ANY:
        return StreamState.ANY
    return expected.value


class KurrentEventStore:
    """Reads and appends event streams.

    Appends are atomic per call. The result's `next_expected_version` is derived from the expected
    revision, so only an `ANY` append costs an extra read.
    """

    def __init__(self, client: AsyncKurrentDBClient, codec: EventCodec | None = None) -> None:
        self._client = client
        self._codec = codec or EventCodec()

    async def stream_exists(self, stream_id: str) -> bool:
        return await self._client.get_current_version(stream_id) != StreamState.NO_STREAM

    async def get_stream_events(
        self, stream_id: str, from_version: int = 0, max_count: int | None = None
    ) -> Sequence[StreamEventEnvelope[object]]:
        """Reads forward from `from_version`.

        Raises:
            NotFoundException: If the stream does not exist.
        """
        try:
            recorded = await self._client.get_stream(
                stream_id,
                stream_position=from_version,
                limit=max_count if max_count is not None else sys.maxsize,
            )
        except NotFoundError as error:
            message = f"Stream '{stream_id}' was not found."
            raise NotFoundException(message, cause=error) from error
        return [self._codec.decode(event) for event in recorded]

    async def append_events(
        self,
        stream_id: str,
        events: Sequence[StreamEventEnvelope[object]],
        expected_version: ExpectedStreamVersion = ExpectedStreamVersion.ANY,
    ) -> AppendResult:
        """Appends `events` if the stream is at `expected_version`.

        Raises:
            WrongExpectedVersionException: If the stream moved on since it was read.
        """
        if not events:
            return AppendResult(await self._current_revision(stream_id, expected_version))
        try:
            log_position = await self._client.append_to_stream(
                stream_id,
                events=[self._codec.encode(envelope) for envelope in events],
                current_version=_to_client_version(expected_version),
            )
        except WrongCurrentVersionError as error:
            raise WrongExpectedVersionException(
                stream_id, expected_version.value, error.actual_version
            ) from error
        if expected_version == ExpectedStreamVersion.ANY:
            next_version = await self._current_revision(stream_id, expected_version)
        else:
            next_version = expected_version.value + len(events)
        return AppendResult(next_expected_version=next_version, log_position=log_position)

    async def subscribe_all(
        self, *, after_position: int | None = None, resolve_links: bool = False
    ) -> AsyncIterator[RecordedEvent]:
        """Streams user events of the whole database, strictly after `after_position`."""
        subscription = await self._client.subscribe_to_all(
            commit_position=after_position, resolve_links=resolve_links
        )
        try:
            async for recorded in subscription:
                # The server starts *at* the given position; the caller already handled it.
                if after_position is not None and recorded.commit_position <= after_position:
                    continue
                yield recorded
        finally:
            await subscription.stop()

    async def _current_revision(self, stream_id: str, expected: ExpectedStreamVersion) -> int:
        if expected not in (ExpectedStreamVersion.ANY, ExpectedStreamVersion.NO_STREAM):
            return expected.value
        current = await self._client.get_current_version(stream_id)
        return -1 if current == StreamState.NO_STREAM else int(current)
