from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from platform_abstractions.messages import MessageEnvelope, MessageMetadata
from platform_core.type_mapper import TypeMapper
from platform_serialization import EnvelopeSerializer, PrimitiveSerializer, SerializationException


@dataclass(frozen=True, kw_only=True)
class OrderPlaced:
    order_id: UUID = field(default_factory=uuid4)
    total: Decimal = Decimal("10.50")
    placed_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    tags: tuple[str, ...] = ()


@pytest.fixture
def envelope_serializer(serializer: PrimitiveSerializer) -> EnvelopeSerializer:
    mapper = TypeMapper()
    mapper.register(OrderPlaced, name="order_placed")
    return EnvelopeSerializer(serializer, mapper)


def _envelope(message: OrderPlaced) -> MessageEnvelope[object]:
    metadata = MessageMetadata(
        message_id=uuid4(),
        name="order_placed",
        type="order_placed",
        correlation_id=uuid4(),
        causation_id=uuid4(),
        headers={"tenant": "acme"},
    )
    return MessageEnvelope(message=message, metadata=metadata)


def should_round_trip_envelope_when_type_is_resolved_from_metadata(
    envelope_serializer: EnvelopeSerializer,
) -> None:
    original = _envelope(OrderPlaced(tags=("x",)))

    restored = envelope_serializer.deserialize(envelope_serializer.serialize(original))

    assert restored.message == original.message
    assert restored.metadata == original.metadata


def should_round_trip_envelope_when_type_is_explicit(
    envelope_serializer: EnvelopeSerializer,
) -> None:
    original = _envelope(OrderPlaced())

    restored = envelope_serializer.deserialize_as(
        envelope_serializer.serialize(original), OrderPlaced
    )

    assert restored.message == original.message


def should_raise_when_message_type_is_not_registered(
    envelope_serializer: EnvelopeSerializer,
) -> None:
    original = _envelope(OrderPlaced())
    renamed = MessageEnvelope(
        message=original.message,
        metadata=MessageMetadata(message_id=uuid4(), name="x", type="missing_type"),
    )

    with pytest.raises(SerializationException, match="missing_type"):
        envelope_serializer.deserialize(envelope_serializer.serialize(renamed))


def should_raise_when_envelope_is_malformed(envelope_serializer: EnvelopeSerializer) -> None:
    malformed = envelope_serializer._serializer.encode({"unexpected": 1})  # noqa: SLF001

    with pytest.raises(SerializationException, match="metadata"):
        envelope_serializer.deserialize(malformed)


def should_expose_underlying_content_type(envelope_serializer: EnvelopeSerializer) -> None:
    assert envelope_serializer.content_type in {"application/json", "application/x-msgpack"}
