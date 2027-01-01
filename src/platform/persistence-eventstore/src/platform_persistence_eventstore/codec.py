"""Converts between stream event envelopes and KurrentDB events.

The payload is the serialized event. Its stable type name (from the `TypeMapper`) travels as the
KurrentDB event type, and the correlation ids travel in the event metadata, so the stream stays
readable by other tools and survives class renames. Only registered types can be decoded, so a
stored type name can never choose an arbitrary class to instantiate.
"""

import json
from typing import Any
from uuid import UUID, uuid4

from kurrentdbclient import NewEvent, RecordedEvent

from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_abstractions.serialization import Serializer
from platform_core.type_mapper import TypeMapper, default_type_mapper
from platform_serialization import JsonSerializer
from platform_serialization.errors import SerializationException

_JSON = "application/json"
_BINARY = "application/octet-stream"


def _parse_uuid(value: object) -> UUID | None:
    try:
        return UUID(str(value))
    except ValueError:
        return None


class EventCodec:
    """Encodes envelopes as `NewEvent` and decodes `RecordedEvent` back to envelopes."""

    def __init__(
        self, serializer: Serializer | None = None, type_mapper: TypeMapper | None = None
    ) -> None:
        self._serializer: Serializer = serializer or JsonSerializer()
        self._type_mapper = type_mapper or default_type_mapper

    @property
    def type_mapper(self) -> TypeMapper:
        return self._type_mapper

    def type_name_of(self, value_type: type) -> str:
        return self._type_mapper.name_of(value_type)

    def encode(self, envelope: StreamEventEnvelope[object]) -> NewEvent:
        """Builds the KurrentDB event; the envelope's event id becomes the stored event id."""
        metadata: dict[str, str] = {}
        if envelope.metadata.correlation_id is not None:
            metadata["correlation_id"] = str(envelope.metadata.correlation_id)
        if envelope.metadata.causation_id is not None:
            metadata["causation_id"] = str(envelope.metadata.causation_id)
        content_type = _JSON if self._serializer.content_type == _JSON else _BINARY
        return NewEvent(
            type=self.type_name_of(type(envelope.data)),
            data=self._serializer.serialize(envelope.data),
            metadata=json.dumps(metadata).encode() if metadata else b"",
            content_type=content_type,
            id=_parse_uuid(envelope.metadata.event_id) or uuid4(),
        )

    def decode(self, recorded: RecordedEvent) -> StreamEventEnvelope[object]:
        """Rebuilds the envelope of a stored event.

        Raises:
            SerializationException: If the type name is unknown or the payload is invalid.
        """
        event_type = self._type_mapper.try_type_of(recorded.type)
        if event_type is None:
            message = f"No event type is registered under '{recorded.type}'."
            raise SerializationException(message)
        data = self._serializer.deserialize(recorded.data, event_type)
        stored: dict[str, Any] = json.loads(recorded.metadata) if recorded.metadata else {}
        return StreamEventEnvelope(
            data=data,
            metadata=StreamEventMetadata(
                event_id=str(recorded.id),
                stream_position=recorded.stream_position,
                log_position=recorded.commit_position,
                correlation_id=_parse_uuid(stored["correlation_id"])
                if "correlation_id" in stored
                else None,
                causation_id=_parse_uuid(stored["causation_id"])
                if "causation_id" in stored
                else None,
            ),
        )
