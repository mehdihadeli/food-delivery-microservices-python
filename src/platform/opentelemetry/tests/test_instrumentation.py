from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from platform_opentelemetry import TelemetryHandle, instrument_fastapi, uninstrument_fastapi


@pytest.fixture
async def client(handle: TelemetryHandle) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()

    @app.get("/items/{item_id}")
    async def read_item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "Healthy"}

    instrument_fastapi(app, handle)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    uninstrument_fastapi(app)


def server_spans(exporter: InMemorySpanExporter) -> list[str]:
    return [span.name for span in exporter.get_finished_spans() if span.kind is SpanKind.SERVER]


async def should_trace_request_when_path_is_not_excluded(
    client: httpx.AsyncClient, span_exporter: InMemorySpanExporter
) -> None:
    response = await client.get("/items/5")

    assert response.status_code == 200
    assert server_spans(span_exporter) == ["GET /items/5"]


async def should_not_trace_request_when_path_is_health_probe(
    client: httpx.AsyncClient, span_exporter: InMemorySpanExporter
) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert server_spans(span_exporter) == []
