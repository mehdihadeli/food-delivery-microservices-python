"""Serialization of message envelopes (metadata + payload) in any supported format."""

from collections.abc import Mapping
from typing import cast

from platform_abstractions.messages import MessageEnvelope, MessageMetadata
from platform_abstractions.serialization import TypeResolver
from platform_serialization.errors import SerializationException
from platform_serialization.serializers import PrimitiveSerializer

_METADATA = "metadata"
_MESSAGE = "message"


class EnvelopeSerializer:
    """Writes ``{"metadata": ..., "message": ...}`` and resolves the payload type from metadata.

    The wire name stored in ``metadata.type`` is mapped back to a Python type with the supplied
    ``TypeResolver``, so consumers can deserialize without knowing the message class up front.
    """

    def __init__(self, serializer: PrimitiveSerializer, type_resolver: TypeResolver) -> None:
        self._serializer = serializer
        self._type_resolver = type_resolver

    @property
    def content_type(self) -> str:
        return self._serializer.content_type

    def serialize(self, envelope: MessageEnvelope[object]) -> bytes:
        wire = {
            _METADATA: self._serializer.to_primitives(envelope.metadata),
            _MESSAGE: self._serializer.to_primitives(envelope.message),
        }
        return self._serializer.encode(wire)

    def deserialize(self, data: bytes) -> MessageEnvelope[object]:
        """Decode an envelope, resolving the message type from ``metadata.type``."""
        metadata, payload = self._split(data)
        try:
            message_type = self._type_resolver.type_of(metadata.type)
        except KeyError as exc:
            message = f"Unknown message type '{metadata.type}'."
            raise SerializationException(message, cause=exc) from exc
        return MessageEnvelope(
            message=self._serializer.from_primitives(payload, message_type),
            metadata=metadata,
        )

    def deserialize_as[T](self, data: bytes, message_type: type[T]) -> MessageEnvelope[T]:
        """Decode an envelope into an explicit message type."""
        metadata, payload = self._split(data)
        return MessageEnvelope(
            message=self._serializer.from_primitives(payload, message_type),
            metadata=metadata,
        )

    def _split(self, data: bytes) -> tuple[MessageMetadata, object]:
        decoded = self._serializer.decode(data)
        if not isinstance(decoded, Mapping) or _METADATA not in decoded or _MESSAGE not in decoded:
            message = "Envelope payload must contain 'metadata' and 'message'."
            raise SerializationException(message)
        wire = cast("Mapping[str, object]", decoded)
        metadata = self._serializer.from_primitives(wire[_METADATA], MessageMetadata)
        return metadata, wire[_MESSAGE]
