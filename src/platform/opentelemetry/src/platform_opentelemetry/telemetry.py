"""Creates and wires the tracer, meter and logger providers."""

import logging
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from logging import getLogger

from opentelemetry import metrics, trace
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.logs import set_logger_provider
from opentelemetry.metrics import Meter
from opentelemetry.sdk.logs import LoggerProvider, LogRecordProcessor
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.trace import Tracer

from platform_opentelemetry.enrichment import ApplicationLogEnricher
from platform_opentelemetry.exporters import (
    create_log_exporters,
    create_metric_exporters,
    create_span_exporters,
)
from platform_opentelemetry.options import OpenTelemetryOptions
from platform_opentelemetry.processors import FixHttpRouteSpanProcessor
from platform_opentelemetry.resource import build_resource
from platform_opentelemetry.views import http_server_duration_views

logger = getLogger(__name__)


@dataclass
class TelemetryHandle:
    """The configured providers; flush and shut them down when the application stops."""

    options: OpenTelemetryOptions
    resource: Resource
    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    logger_provider: LoggerProvider
    log_handler: LoggingHandler | None = None
    _attached_to: logging.Logger | None = field(default=None, repr=False)

    def tracer(self, name: str | None = None) -> Tracer:
        return self.tracer_provider.get_tracer(name or self.options.instrumentation_name)

    def meter(self, name: str | None = None) -> Meter:
        return self.meter_provider.get_meter(name or self.options.instrumentation_name)

    def force_flush(self) -> None:
        self.tracer_provider.force_flush()
        self.meter_provider.force_flush()
        self.logger_provider.force_flush()

    def shutdown(self) -> None:
        if self.log_handler is not None and self._attached_to is not None:
            self._attached_to.removeHandler(self.log_handler)
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()
        self.logger_provider.shutdown()


def configure_telemetry(  # noqa: PLR0913
    options: OpenTelemetryOptions | None = None,
    *,
    span_processors: Sequence[SpanProcessor] = (),
    metric_readers: Sequence[MetricReader] = (),
    log_processors: Sequence[LogRecordProcessor] = (),
    install_global: bool = True,
    root_logger: logging.Logger | None = None,
) -> TelemetryHandle:
    """Builds providers from ``options`` (exporters are skipped when disabled or in ``test``).

    ``span_processors``, ``metric_readers`` and ``log_processors`` add to the configured exporters;
    tests pass in-memory ones. ``install_global=False`` avoids touching the process-wide
    OpenTelemetry providers, which the SDK allows to be set only once.
    """
    options = options or OpenTelemetryOptions()
    resource = build_resource(options)

    tracer_provider = TracerProvider(
        resource=resource, sampler=ParentBased(TraceIdRatioBased(options.trace_sample_ratio))
    )
    if options.enabled and options.fix_http_route:
        tracer_provider.add_span_processor(FixHttpRouteSpanProcessor())
    for span_exporter in create_span_exporters(options):
        tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))
    for span_processor in span_processors:
        tracer_provider.add_span_processor(span_processor)

    readers: list[MetricReader] = [
        PeriodicExportingMetricReader(
            metric_exporter, export_interval_millis=options.metric_export_interval_seconds * 1000
        )
        for metric_exporter in create_metric_exporters(options)
    ]
    readers.extend(metric_readers)
    meter_provider = MeterProvider(
        resource=resource, metric_readers=readers, views=http_server_duration_views()
    )

    logger_provider = LoggerProvider(resource=resource)
    log_exporters = create_log_exporters(options)
    for log_exporter in log_exporters:
        logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))
    for log_processor in log_processors:
        logger_provider.add_log_record_processor(log_processor)

    handle = TelemetryHandle(
        options=options,
        resource=resource,
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
        logger_provider=logger_provider,
    )
    if log_exporters or log_processors:
        _attach_log_handler(handle, root_logger or logging.getLogger())

    if install_global:
        trace.set_tracer_provider(tracer_provider)
        metrics.set_meter_provider(meter_provider)
        set_logger_provider(logger_provider)
    logger.info(
        "Telemetry configured for %s (%s)", options.resolved_service_name, options.environment
    )
    return handle


def _attach_log_handler(handle: TelemetryHandle, target: logging.Logger) -> None:
    handler = LoggingHandler(level=handle.options.log_level, logger_provider=handle.logger_provider)
    handler.addFilter(ApplicationLogEnricher())
    target.addHandler(handler)
    handle.log_handler = handler
    handle._attached_to = target  # noqa: SLF001


@contextmanager
def telemetry(options: OpenTelemetryOptions | None = None) -> Generator[TelemetryHandle]:
    """Configures telemetry for the duration of the block, then flushes and shuts it down."""
    handle = configure_telemetry(options)
    try:
        yield handle
    finally:
        handle.force_flush()
        handle.shutdown()
