"""Fixtures for Catalogs correlation id and telemetry tests.

Spans are captured in memory through a private tracer provider, so no global
OpenTelemetry state or OTLP exporter is involved.
"""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from catalogs.shared.extensions.web_application.correlation import CorrelationIdMiddleware
from platform_core.messages import current_correlation_id
from platform_opentelemetry import (
    OpenTelemetryOptions,
    TelemetryHandle,
    configure_telemetry,
    instrument_fastapi,
    uninstrument_fastapi,
)


@pytest.fixture
def telemetry_exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def telemetry_handle(telemetry_exporter: InMemorySpanExporter) -> Iterator[TelemetryHandle]:
    handle = configure_telemetry(
        OpenTelemetryOptions(service_name="catalogs", environment="test"),
        span_processors=[SimpleSpanProcessor(telemetry_exporter)],
        install_global=False,
    )
    yield handle
    handle.shutdown()


@pytest.fixture
def telemetry_client(telemetry_handle: TelemetryHandle) -> Iterator[TestClient]:
    """Catalogs-like app with correlation middleware and in-memory span capture."""
    app = FastAPI()

    @app.get("/read")
    async def read() -> dict[str, str]:
        return {"bound": str(current_correlation_id())}

    @app.get("/alive")
    async def alive() -> dict[str, str]:
        return {"status": "alive"}

    app.add_middleware(CorrelationIdMiddleware)
    instrument_fastapi(app, telemetry_handle)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        uninstrument_fastapi(app)
