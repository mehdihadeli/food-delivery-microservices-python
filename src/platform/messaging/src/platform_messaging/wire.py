"""Translation between message envelopes and transport frames (body plus headers)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from platform_abstractions.messages import (
    MessageEnvelope,
    MessageHeaders,
    MessageMetadata,
    iter_headers,
)
from platform_abstractions.serialization import Serializer
from platform_core.events import new_event_id, utc_now
from platform_core.naming import underscore
from platform_core.type_mapper import TypeMapper
from platform_serialization.errors import SerializationException

_RESERVED_HEADERS = frozenset(
    {
        MessageHeaders.MESSAGE_ID,
        MessageHeaders.MESSAGE_TYPE,
        MessageHeaders.MESSAGE_NAME,
        MessageHeaders.CORRELATION_ID,
        MessageHeaders.CAUSATION_ID,
        MessageHeaders.CREATED,
    }
)


@dataclass(frozen=True, slots=True)
class WireMessage:
    """A message as it travels: the serialized payload and the transport properties.

    The envelope metadata is spread over `headers` (all of `message-id`, `message-type`,
    `correlation-id` ...) and mirrored in the native properties of the transport.
    """

    body: bytes
    headers: Mapping[str, str] = field(default_factory=dict)
    message_id: str | None = None
    correlation_id: str | None = None
    message_type: str | None = None
    content_type: str | None = None
    created: datetime | None = None


def parse_uuid(value: object) -> UUID | None:
    """Parses a UUID from text or bytes; None when absent or malformed."""
    if value is None:
        return None
    text = value.decode() if isinstance(value, bytes) else str(value)
    try:
        return UUID(text)
    except ValueError:
        return None


def _parse_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _text(value: object) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


class WireCodec:
    """Encodes envelopes to `WireMessage` and decodes frames back into envelopes.

    Args:
        serializer: Serializes message payloads (JSON by default in this package).
        type_mapper: Resolves wire type names to classes; only registered types can be decoded.
    """

    def __init__(self, serializer: Serializer, type_mapper: TypeMapper) -> None:
        self._serializer = serializer
        self._type_mapper = type_mapper

    def encode(self, envelope: MessageEnvelope[Any]) -> WireMessage:
        metadata = envelope.metadata
        return WireMessage(
            body=self._serializer.serialize(envelope.message),
            headers=dict(iter_headers(metadata)),
            message_id=str(metadata.message_id),
            correlation_id=None
            if metadata.correlation_id is None
            else str(metadata.correlation_id),
            message_type=metadata.type,
            content_type=self._serializer.content_type,
            created=metadata.created,
        )

    def decode_metadata(self, wire: WireMessage, *, default_name: str = "") -> MessageMetadata:
        """Rebuilds the metadata; ids missing from the frame are generated.

        A missing correlation id starts a new correlation, so everything a consumer publishes
        while handling the message can still be traced together.
        """
        headers = wire.headers
        message_id = (
            parse_uuid(headers.get(MessageHeaders.MESSAGE_ID))
            or parse_uuid(wire.message_id)
            or new_event_id()
        )
        correlation_id = (
            parse_uuid(headers.get(MessageHeaders.CORRELATION_ID))
            or parse_uuid(wire.correlation_id)
            or new_event_id()
        )
        created = _parse_datetime(headers.get(MessageHeaders.CREATED)) or wire.created or utc_now()
        return MessageMetadata(
            message_id=message_id,
            name=_text(headers.get(MessageHeaders.MESSAGE_NAME) or default_name),
            type=_text(headers.get(MessageHeaders.MESSAGE_TYPE) or wire.message_type or ""),
            created=created,
            correlation_id=correlation_id,
            causation_id=parse_uuid(headers.get(MessageHeaders.CAUSATION_ID)),
            headers={
                key: _text(value)
                for key, value in headers.items()
                if key not in _RESERVED_HEADERS and value is not None
            },
        )

    def decode_as[T](self, wire: WireMessage, message_type: type[T]) -> MessageEnvelope[T]:
        """Decodes a frame whose payload type the caller already knows.

        Raises:
            SerializationException: If the payload does not match `message_type`.
        """
        metadata = self.decode_metadata(wire, default_name=underscore(message_type))
        if not metadata.type:
            metadata = MessageMetadata(
                message_id=metadata.message_id,
                name=metadata.name,
                type=self._type_mapper.name_of(message_type),
                created=metadata.created,
                correlation_id=metadata.correlation_id,
                causation_id=metadata.causation_id,
                headers=metadata.headers,
            )
        message = self._serializer.deserialize(wire.body, message_type)
        return MessageEnvelope(message=message, metadata=metadata)

    def decode(self, wire: WireMessage) -> MessageEnvelope[Any]:
        """Decodes a frame, resolving the payload type from its `message-type` header.

        Raises:
            SerializationException: If the type is missing, unknown or the payload is invalid.
        """
        type_name = _text(wire.headers.get(MessageHeaders.MESSAGE_TYPE) or wire.message_type or "")
        message_type = self._type_mapper.try_type_of(type_name) if type_name else None
        if message_type is None:
            message = f"Unknown message type '{type_name}'."
            raise SerializationException(message)
        return self.decode_as(wire, message_type)
