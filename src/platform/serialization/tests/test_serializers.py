from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

import pytest
from pydantic import BaseModel

from platform_serialization import (
    JsonSerializer,
    MessagePackSerializer,
    PrimitiveSerializer,
    SerializationException,
    SerializationFormat,
    create_serializer,
)


class Status(StrEnum):
    NEW = "new"
    PAID = "paid"


@dataclass(frozen=True, kw_only=True)
class OrderPlaced:
    order_id: UUID = field(default_factory=uuid4)
    total: Decimal = Decimal("10.50")
    status: Status = Status.NEW
    placed_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    tags: tuple[str, ...] = ()


class Customer(BaseModel):
    name: str
    age: int


def should_round_trip_dataclass_when_serializing(serializer: PrimitiveSerializer) -> None:
    original = OrderPlaced(total=Decimal("99.99"), status=Status.PAID, tags=("a", "b"))

    restored = serializer.deserialize(serializer.serialize(original), OrderPlaced)

    assert restored == original


def should_round_trip_pydantic_model_when_serializing(serializer: PrimitiveSerializer) -> None:
    original = Customer(name="Ada", age=36)

    assert serializer.deserialize(serializer.serialize(original), Customer) == original


def should_round_trip_builtin_collections_when_serializing(
    serializer: PrimitiveSerializer,
) -> None:
    original = {"id": str(uuid4()), "items": [1, 2, 3]}

    assert serializer.deserialize(serializer.serialize(original), dict) == original


def should_expose_content_type_when_asked() -> None:
    assert JsonSerializer().content_type == "application/json"
    assert MessagePackSerializer().content_type == "application/x-msgpack"


def should_emit_utf8_json_when_using_json_serializer() -> None:
    payload = JsonSerializer().serialize(Customer(name="Zoë", age=1))

    assert payload == '{"name":"Zoë","age":1}'.encode()


def should_produce_smaller_payload_when_using_message_pack() -> None:
    value = Customer(name="Ada Lovelace", age=36)

    assert len(MessagePackSerializer().serialize(value)) < len(JsonSerializer().serialize(value))


def should_raise_serialization_exception_when_payload_does_not_match_type(
    serializer: PrimitiveSerializer,
) -> None:
    payload = serializer.serialize({"name": "Ada"})

    with pytest.raises(SerializationException) as error:
        serializer.deserialize(payload, Customer)

    assert error.value.status_code == 400


@pytest.mark.parametrize("serializer_type", [JsonSerializer, MessagePackSerializer])
def should_raise_serialization_exception_when_payload_is_garbage(
    serializer_type: type[PrimitiveSerializer],
) -> None:
    with pytest.raises(SerializationException):
        serializer_type().deserialize(b"\xc1\xff{not-valid", Customer)


def should_raise_serialization_exception_when_value_is_not_serializable(
    serializer: PrimitiveSerializer,
) -> None:
    with pytest.raises(SerializationException):
        serializer.serialize(object())


@pytest.mark.parametrize(
    ("serialization_format", "expected"),
    [
        (SerializationFormat.JSON, JsonSerializer),
        ("json", JsonSerializer),
        (SerializationFormat.MESSAGE_PACK, MessagePackSerializer),
        ("message_pack", MessagePackSerializer),
    ],
)
def should_create_matching_serializer_when_format_is_given(
    serialization_format: SerializationFormat | str, expected: type[PrimitiveSerializer]
) -> None:
    assert isinstance(create_serializer(serialization_format), expected)


def should_raise_value_error_when_format_is_unknown() -> None:
    with pytest.raises(ValueError, match="xml"):
        create_serializer("xml")
