"""Tests for the Catalogs correlation id middleware."""

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from catalogs.shared.extensions.web_application.correlation import (
    CORRELATION_ID_HEADER,
    CORRELATION_ID_SPAN_ATTRIBUTE,
)
from platform_core.messages import current_correlation_id


def should_generate_correlation_id_when_header_is_missing(telemetry_client: TestClient) -> None:
    response = telemetry_client.get("/read")

    returned = response.headers[CORRELATION_ID_HEADER]
    assert UUID(returned).version == 4


def should_echo_correlation_id_when_header_is_valid(telemetry_client: TestClient) -> None:
    supplied = str(uuid4())

    response = telemetry_client.get("/read", headers={CORRELATION_ID_HEADER: supplied})

    assert response.headers[CORRELATION_ID_HEADER] == supplied


def should_replace_correlation_id_when_header_is_malformed(telemetry_client: TestClient) -> None:
    malformed = "not-a-uuid"

    response = telemetry_client.get("/read", headers={CORRELATION_ID_HEADER: malformed})

    returned = response.headers[CORRELATION_ID_HEADER]
    assert returned != malformed
    assert UUID(returned).version == 4


def should_bind_correlation_id_when_handling_request(telemetry_client: TestClient) -> None:
    supplied = str(uuid4())

    response = telemetry_client.get("/read", headers={CORRELATION_ID_HEADER: supplied})

    assert response.json() == {"bound": supplied}


def should_unbind_correlation_id_when_request_completes(telemetry_client: TestClient) -> None:
    telemetry_client.get("/read")

    assert current_correlation_id() is None


def should_record_correlation_id_on_span_when_request_is_traced(
    telemetry_client: TestClient,
    telemetry_exporter: InMemorySpanExporter,
) -> None:
    supplied = str(uuid4())

    telemetry_client.get("/read", headers={CORRELATION_ID_HEADER: supplied})

    server_spans = [
        span for span in telemetry_exporter.get_finished_spans() if span.kind == SpanKind.SERVER
    ]
    assert len(server_spans) == 1
    attributes = server_spans[0].attributes
    assert attributes is not None
    assert attributes[CORRELATION_ID_SPAN_ATTRIBUTE] == supplied
