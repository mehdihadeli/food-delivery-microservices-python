"""Where a `$all` subscription remembers how far it has processed."""

import json
from datetime import UTC, datetime

from kurrentdbclient import AsyncKurrentDBClient, NewEvent, StreamState
from kurrentdbclient.exceptions import NotFoundError, WrongCurrentVersionError

CHECKPOINT_EVENT_TYPE = "platform.eventstore.CheckpointStored"
"""Event type of the records in a checkpoint stream; subscriptions skip them."""


def checkpoint_stream_name(subscription_id: str) -> str:
    return f"checkpoint_{subscription_id}"


class InMemoryCheckpointRepository:
    """Checkpoints kept in process memory; they are lost when the process stops."""

    def __init__(self) -> None:
        self._positions: dict[str, int] = {}

    async def load(self, subscription_id: str) -> int | None:
        return self._positions.get(subscription_id)

    async def store(self, subscription_id: str, position: int) -> None:
        self._positions[subscription_id] = position


class KurrentCheckpointRepository:
    """Checkpoints in a dedicated KurrentDB stream per subscription.

    The stream keeps only the latest checkpoint (`$maxCount` = 1).
    """

    def __init__(self, client: AsyncKurrentDBClient) -> None:
        self._client = client

    async def load(self, subscription_id: str) -> int | None:
        try:
            events = await self._client.get_stream(
                checkpoint_stream_name(subscription_id), backwards=True, limit=1
            )
        except NotFoundError:
            return None
        if not events:
            return None
        position = json.loads(events[0].data).get("position")
        return None if position is None else int(position)

    async def store(self, subscription_id: str, position: int) -> None:
        stream = checkpoint_stream_name(subscription_id)
        event = NewEvent(
            type=CHECKPOINT_EVENT_TYPE,
            data=json.dumps(
                {
                    "subscription_id": subscription_id,
                    "position": position,
                    "checkpointed_at": datetime.now(UTC).isoformat(),
                }
            ).encode(),
        )
        try:
            await self._client.append_to_stream(
                stream, events=[event], current_version=StreamState.EXISTS
            )
        except WrongCurrentVersionError:
            # First checkpoint: the stream does not exist yet. Cap it at one event, then append.
            await self._client.set_stream_metadata(
                stream, metadata={"$maxCount": 1}, current_version=StreamState.NO_STREAM
            )
            await self._client.append_to_stream(
                stream, events=[event], current_version=StreamState.NO_STREAM
            )
