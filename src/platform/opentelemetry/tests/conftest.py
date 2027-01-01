import logging
from collections.abc import Iterator

import pytest
from opentelemetry.sdk.logs.export import InMemoryLogRecordExporter, SimpleLogRecordProcessor
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from platform_opentelemetry import OpenTelemetryOptions, TelemetryHandle, configure_telemetry


@pytest.fixture
def span_exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def log_exporter() -> InMemoryLogRecordExporter:
    return InMemoryLogRecordExporter()


@pytest.fixture
def metric_reader() -> InMemoryMetricReader:
    return InMemoryMetricReader()


@pytest.fixture
def app_logger() -> Iterator[logging.Logger]:
    """A private logger so tests never touch the root logger's handlers."""
    logger = logging.getLogger("platform.opentelemetry.tests")
    logger.setLevel(logging.DEBUG)
    yield logger
    logger.handlers.clear()


@pytest.fixture
def handle(
    span_exporter: InMemorySpanExporter,
    log_exporter: InMemoryLogRecordExporter,
    metric_reader: InMemoryMetricReader,
    app_logger: logging.Logger,
) -> Iterator[TelemetryHandle]:
    options = OpenTelemetryOptions(
        service_name="catalogs", service_version="1.2.3", environment="test"
    )
    telemetry_handle = configure_telemetry(
        options,
        span_processors=[SimpleSpanProcessor(span_exporter)],
        metric_readers=[metric_reader],
        log_processors=[SimpleLogRecordProcessor(log_exporter)],
        install_global=False,
        root_logger=app_logger,
    )
    yield telemetry_handle
    telemetry_handle.shutdown()
