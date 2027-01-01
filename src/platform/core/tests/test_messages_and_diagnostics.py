from uuid import uuid4

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, StatusCode

from platform_abstractions.messages import MessageMetadata
from platform_core.diagnostics import ActivityRunner, TelemetryTags
from platform_core.events import IntegrationEventBase
from platform_core.messages import (
    ContextVarMessageMetadataAccessor,
    MessageEnvelopeFactory,
    current_correlation_id,
    use_correlation_id,
)
from platform_core.type_mapper import TypeMapper


class SampleMessage(IntegrationEventBase):
    pass


class PlainMessage:
    pass


@pytest.fixture
def span_exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def runner(span_exporter: InMemorySpanExporter) -> ActivityRunner:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(span_exporter))
    return ActivityRunner(provider.get_tracer("tests"))


async def should_record_span_with_attributes_when_action_succeeds(
    runner: ActivityRunner, span_exporter: InMemorySpanExporter
) -> None:
    async def action(_span: object) -> int:
        return 42

    result = await runner.execute(
        "work", action, kind=SpanKind.SERVER, attributes={TelemetryTags.REQUEST_NAME: "w"}
    )

    [span] = span_exporter.get_finished_spans()
    assert result == 42
    assert span.name == "work"
    assert span.kind == SpanKind.SERVER
    assert span.attributes is not None
    assert span.attributes[TelemetryTags.REQUEST_NAME] == "w"
    assert span.status.status_code == StatusCode.UNSET


async def should_mark_span_as_error_and_reraise_when_action_fails(
    runner: ActivityRunner, span_exporter: InMemorySpanExporter
) -> None:
    async def action(_span: object) -> None:
        message = "kaput"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="kaput"):
        await runner.execute("work", action)

    [span] = span_exporter.get_finished_spans()
    assert span.status.status_code == StatusCode.ERROR
    assert [event.name for event in span.events] == ["exception"]


def should_build_envelope_from_message_fields_when_message_has_ids() -> None:
    mapper = TypeMapper()
    message = SampleMessage()
    correlation_id = uuid4()

    envelope = MessageEnvelopeFactory(mapper).create(
        message, correlation_id=correlation_id, headers={"tenant": "acme"}
    )

    assert envelope.message is message
    assert envelope.metadata.message_id == message.message_id
    assert envelope.metadata.created == message.created
    assert envelope.metadata.name == "sample_message"
    assert envelope.metadata.type == mapper.name_of(SampleMessage)
    assert envelope.metadata.correlation_id == correlation_id
    assert envelope.metadata.headers == {"tenant": "acme"}


def should_generate_ids_when_message_has_none() -> None:
    envelope = MessageEnvelopeFactory(TypeMapper()).create(PlainMessage())

    assert envelope.metadata.message_id is not None
    assert envelope.metadata.name == "plain_message"


def should_expose_current_message_when_metadata_is_in_use() -> None:
    accessor = ContextVarMessageMetadataAccessor()
    correlation_id = uuid4()
    metadata = MessageMetadata(
        message_id=uuid4(), name="n", type="t", correlation_id=correlation_id
    )

    with accessor.use(metadata):
        assert accessor.get_correlation_id() == correlation_id
        assert accessor.get_causation_id() == metadata.message_id

    assert accessor.get_correlation_id() is None
    assert accessor.get_causation_id() is None


def should_fall_back_to_context_correlation_when_no_message_is_in_use() -> None:
    correlation_id = uuid4()

    with use_correlation_id(correlation_id):
        assert current_correlation_id() == correlation_id
        assert ContextVarMessageMetadataAccessor().get_correlation_id() == correlation_id

    assert current_correlation_id() is None
