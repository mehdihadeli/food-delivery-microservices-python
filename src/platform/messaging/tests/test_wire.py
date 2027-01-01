from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from platform_abstractions.messages import MessageHeaders
from platform_core.messages import MessageEnvelopeFactory
from platform_core.type_mapper import TypeMapper
from platform_messaging.wire import WireCodec, WireMessage, parse_uuid
from platform_serialization.errors import SerializationException


@dataclass(frozen=True)
class WireOrderShipped:
    order_id: int
    note: str


def should_round_trip_an_envelope_when_the_type_is_registered(
    codec: WireCodec, type_mapper: TypeMapper, envelope_factory: MessageEnvelopeFactory
) -> None:
    type_mapper.register(WireOrderShipped)
    correlation = uuid4()
    envelope = envelope_factory.create(
        WireOrderShipped(order_id=7, note="fragile"),
        correlation_id=correlation,
        headers={"tenant": "acme"},
    )

    decoded = codec.decode(codec.encode(envelope))

    assert decoded.message == WireOrderShipped(order_id=7, note="fragile")
    assert decoded.metadata.message_id == envelope.metadata.message_id
    assert decoded.metadata.correlation_id == correlation
    assert decoded.metadata.name == "wire_order_shipped"
    assert decoded.metadata.headers == {"tenant": "acme"}


def should_mirror_metadata_in_native_properties_when_encoding(
    codec: WireCodec, type_mapper: TypeMapper, envelope_factory: MessageEnvelopeFactory
) -> None:
    type_mapper.register(WireOrderShipped)
    envelope = envelope_factory.create(WireOrderShipped(order_id=1, note=""))

    wire = codec.encode(envelope)

    assert wire.message_id == str(envelope.metadata.message_id)
    assert wire.message_type == envelope.metadata.type
    assert wire.content_type == "application/json"
    assert wire.headers[MessageHeaders.MESSAGE_ID] == wire.message_id


def should_generate_ids_when_the_frame_carries_none(codec: WireCodec) -> None:
    wire = WireMessage(body=b'{"order_id": 1, "note": "x"}')

    envelope = codec.decode_as(wire, WireOrderShipped)

    assert isinstance(envelope.metadata.message_id, UUID)
    assert isinstance(envelope.metadata.correlation_id, UUID)
    assert envelope.metadata.causation_id is None
    assert envelope.metadata.name == "wire_order_shipped"


def should_read_native_properties_when_headers_are_missing(codec: WireCodec) -> None:
    message_id = uuid4()
    wire = WireMessage(
        body=b'{"order_id": 1, "note": "x"}',
        message_id=str(message_id),
        correlation_id=str(uuid4()),
    )

    envelope = codec.decode_as(wire, WireOrderShipped)

    assert envelope.metadata.message_id == message_id


def should_raise_when_the_message_type_is_unknown(codec: WireCodec) -> None:
    wire = WireMessage(body=b"{}", headers={MessageHeaders.MESSAGE_TYPE: "no.such.Type"})

    with pytest.raises(SerializationException):
        codec.decode(wire)


def should_raise_when_the_message_type_is_missing(codec: WireCodec) -> None:
    with pytest.raises(SerializationException):
        codec.decode(WireMessage(body=b"{}"))


def should_raise_when_the_payload_does_not_match_the_type(codec: WireCodec) -> None:
    with pytest.raises(SerializationException):
        codec.decode_as(WireMessage(body=b'{"order_id": "x"}'), WireOrderShipped)


def should_ignore_malformed_ids_when_decoding_metadata(codec: WireCodec) -> None:
    wire = WireMessage(
        body=b"{}",
        headers={MessageHeaders.MESSAGE_ID: "not-a-uuid", MessageHeaders.CREATED: "garbage"},
    )

    metadata = codec.decode_metadata(wire)

    assert isinstance(metadata.message_id, UUID)
    assert metadata.created.tzinfo is not None


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("x", None), (b"x", None), (str(UUID(int=5)), UUID(int=5))],
)
def should_parse_uuids_leniently_when_values_are_untrusted(
    value: object, expected: UUID | None
) -> None:
    assert parse_uuid(value) == expected


def should_decode_byte_header_values_when_the_transport_returns_bytes(codec: WireCodec) -> None:
    wire = WireMessage(
        body=b"{}",
        headers=cast("Any", {MessageHeaders.MESSAGE_NAME: b"custom", "x": b"y"}),
    )

    metadata = codec.decode_metadata(wire)

    assert metadata.name == "custom"
    assert metadata.headers == {"x": "y"}
