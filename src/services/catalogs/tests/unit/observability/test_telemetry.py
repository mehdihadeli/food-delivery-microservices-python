"""Tests for trace recording of health probes in the Catalogs web app."""

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


def should_record_no_span_when_health_url_is_probed(
    telemetry_client: TestClient,
    telemetry_exporter: InMemorySpanExporter,
) -> None:
    response = telemetry_client.get("/alive")

    assert response.status_code == 200
    assert telemetry_exporter.get_finished_spans() == ()
