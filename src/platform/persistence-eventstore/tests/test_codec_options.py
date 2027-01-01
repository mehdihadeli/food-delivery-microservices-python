"""Settings, stream names and the envelope codec."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from kurrentdbclient import RecordedEvent
from pydantic import ValidationError

from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_core.events import DomainEventBase
from platform_core.type_mapper import default_type_mapper
from platform_persistence_eventstore.codec import EventCodec
from platform_persistence_eventstore.options import EventStoreOptions
from platform_persistence_eventstore.stream_name import StreamName
from platform_serialization.errors import SerializationException


@dataclass(frozen=True, kw_only=True)
class CodecSampleEvent(DomainEventBase):
    name: str


default_type_mapper.register(CodecSampleEvent)


def make_envelope(
    name: str = "a", *, correlation_id: UUID | None = None, causation_id: UUID | None = None
) -> StreamEventEnvelope[object]:
    event = CodecSampleEvent(name=name)
    return StreamEventEnvelope(
        data=event,
        metadata=StreamEventMetadata(
            event_id=str(event.event_id),
            stream_position=0,
            correlation_id=correlation_id,
            causation_id=causation_id,
        ),
    )


def as_recorded(new_event, *, position: int = 3) -> RecordedEvent:
    return RecordedEvent(
        type=new_event.type,
        data=new_event.data,
        metadata=new_event.metadata,
        content_type=new_event.content_type,
        id=new_event.id,
        stream_name="s-1",
        stream_position=position,
        commit_position=position + 10,
        prepare_position=position + 10,
        recorded_at=datetime.now(UTC),
    )


def should_build_a_grpc_uri_when_host_and_port_are_set() -> None:
    options = EventStoreOptions(host="kurrent", http_port=2114, tls=True)

    assert options.grpc_connection_string() == "esdb://kurrent:2114?tls=true"


def should_prefer_the_connection_string_when_one_is_configured() -> None:
    options = EventStoreOptions(
        host="ignored", connection_string="kurrentdb://other:2113?tls=false"
    )

    assert options.grpc_connection_string() == "kurrentdb://other:2113?tls=false"


def should_raise_when_no_host_or_connection_string_is_configured(monkeypatch) -> None:
    monkeypatch.delenv("EVENT_STORE_HOST", raising=False)

    with pytest.raises(ValueError, match="EVENT_STORE_HOST"):
        EventStoreOptions().grpc_connection_string()


def should_read_nested_subscription_settings_when_the_environment_defines_them(monkeypatch) -> None:
    monkeypatch.setenv("EVENT_STORE_HOST", "kurrent")
    monkeypatch.setenv("EVENT_STORE_SUBSCRIPTION__SUBSCRIPTION_ID", "orders")
    monkeypatch.setenv("EVENT_STORE_SUBSCRIPTION__RESUBSCRIBE_DELAY_SECONDS", "2.5")
    monkeypatch.setenv("EVENT_STORE_USE_INTERNAL_CHECKPOINTING", "false")

    options = EventStoreOptions()

    assert options.host == "kurrent"
    assert options.subscription.subscription_id == "orders"
    assert options.subscription.resubscribe_delay_seconds == 2.5
    assert options.use_internal_checkpointing is False


def should_reject_a_port_out_of_range_when_options_are_built() -> None:
    with pytest.raises(ValidationError):
        EventStoreOptions(host="kurrent", http_port=70000)


def should_name_the_stream_after_the_aggregate_when_building_a_stream_name() -> None:
    name = StreamName.for_aggregate(CodecSampleEvent, 42)

    assert name.value == "CodecSampleEvent-42"
    assert str(name) == "CodecSampleEvent-42"


@pytest.mark.parametrize("identifier", ["", "   "])
def should_reject_a_blank_aggregate_id_when_building_a_stream_name(identifier: str) -> None:
    with pytest.raises(ValueError, match="aggregate id"):
        StreamName.for_aggregate(CodecSampleEvent, identifier)


def should_reject_a_blank_stream_name_when_constructing_one() -> None:
    with pytest.raises(ValueError, match="stream name"):
        StreamName(" ")


def should_round_trip_an_envelope_when_encoding_and_decoding() -> None:
    codec = EventCodec()
    correlation, causation = uuid4(), uuid4()
    envelope = make_envelope("hello", correlation_id=correlation, causation_id=causation)

    decoded = codec.decode(as_recorded(codec.encode(envelope)))

    assert decoded.data == envelope.data
    assert decoded.metadata.event_id == envelope.metadata.event_id
    assert decoded.metadata.correlation_id == correlation
    assert decoded.metadata.causation_id == causation
    assert decoded.metadata.stream_position == 3
    assert decoded.metadata.log_position == 13


def should_use_the_registered_type_name_when_encoding() -> None:
    codec = EventCodec()

    new_event = codec.encode(make_envelope())

    assert new_event.type == default_type_mapper.name_of(CodecSampleEvent)
    assert new_event.type == codec.type_name_of(CodecSampleEvent)
    assert new_event.content_type == "application/json"
    assert json.loads(new_event.data)["name"] == "a"


def should_leave_metadata_empty_when_the_envelope_has_no_correlation() -> None:
    new_event = EventCodec().encode(make_envelope())

    assert new_event.metadata == b""


def should_keep_the_envelope_event_id_when_it_is_a_uuid() -> None:
    envelope = make_envelope()

    new_event = EventCodec().encode(envelope)

    assert str(new_event.id) == envelope.metadata.event_id


def should_raise_a_serialization_error_when_the_event_type_is_unknown() -> None:
    codec = EventCodec()
    new_event = codec.encode(make_envelope())
    recorded = as_recorded(new_event)
    unknown = RecordedEvent(
        type="nobody.registered.This",
        data=recorded.data,
        metadata=recorded.metadata,
        content_type=recorded.content_type,
        id=recorded.id,
        stream_name=recorded.stream_name,
        stream_position=recorded.stream_position,
        commit_position=recorded.commit_position,
        prepare_position=recorded.prepare_position,
        recorded_at=recorded.recorded_at,
    )

    with pytest.raises(SerializationException, match=r"nobody\.registered\.This"):
        codec.decode(unknown)
