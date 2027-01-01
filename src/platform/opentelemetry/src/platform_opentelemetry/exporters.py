"""Builds the exporters for each signal from ``OpenTelemetryOptions``."""

from collections.abc import Sequence

from opentelemetry.exporter.otlp.proto.grpc.log_exporter import OTLPLogExporter as GrpcLogExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
    OTLPMetricExporter as GrpcMetricExporter,
)
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter as GrpcSpanExporter,
)
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter as HttpLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
    OTLPMetricExporter as HttpMetricExporter,
)
from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
    OTLPSpanExporter as HttpSpanExporter,
)
from opentelemetry.sdk.logs.export import ConsoleLogRecordExporter, LogRecordExporter
from opentelemetry.sdk.metrics.export import ConsoleMetricExporter, MetricExporter
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SpanExporter

from platform_opentelemetry.options import OpenTelemetryOptions, OtlpProtocol

_TRACES_PATH = "/v1/traces"
_METRICS_PATH = "/v1/metrics"
_LOGS_PATH = "/v1/logs"


def _http_url(options: OpenTelemetryOptions, path: str) -> str:
    # With an explicit endpoint the HTTP exporter does not append the signal path itself.
    return options.resolved_otlp_endpoint().rstrip("/") + path


def _grpc_insecure(options: OpenTelemetryOptions) -> bool:
    return options.resolved_otlp_endpoint().lower().startswith("http://")


def create_span_exporters(options: OpenTelemetryOptions) -> Sequence[SpanExporter]:
    exporters: list[SpanExporter] = []
    if options.exports_over_otlp:
        if options.otlp.protocol is OtlpProtocol.GRPC:
            exporters.append(
                GrpcSpanExporter(
                    endpoint=options.resolved_otlp_endpoint(),
                    insecure=_grpc_insecure(options),
                    timeout=options.otlp.timeout_seconds,
                )
            )
        else:
            exporters.append(
                HttpSpanExporter(
                    endpoint=_http_url(options, _TRACES_PATH), timeout=options.otlp.timeout_seconds
                )
            )
    if options.exports_to_console:
        exporters.append(ConsoleSpanExporter())
    return exporters


def create_metric_exporters(options: OpenTelemetryOptions) -> Sequence[MetricExporter]:
    exporters: list[MetricExporter] = []
    if options.exports_over_otlp:
        if options.otlp.protocol is OtlpProtocol.GRPC:
            exporters.append(
                GrpcMetricExporter(
                    endpoint=options.resolved_otlp_endpoint(),
                    insecure=_grpc_insecure(options),
                    timeout=options.otlp.timeout_seconds,
                )
            )
        else:
            exporters.append(
                HttpMetricExporter(
                    endpoint=_http_url(options, _METRICS_PATH), timeout=options.otlp.timeout_seconds
                )
            )
    if options.exports_to_console:
        exporters.append(ConsoleMetricExporter())
    return exporters


def create_log_exporters(options: OpenTelemetryOptions) -> Sequence[LogRecordExporter]:
    exporters: list[LogRecordExporter] = []
    if options.exports_over_otlp:
        if options.otlp.protocol is OtlpProtocol.GRPC:
            exporters.append(
                GrpcLogExporter(
                    endpoint=options.resolved_otlp_endpoint(),
                    insecure=_grpc_insecure(options),
                    timeout=options.otlp.timeout_seconds,
                )
            )
        else:
            exporters.append(
                HttpLogExporter(
                    endpoint=_http_url(options, _LOGS_PATH), timeout=options.otlp.timeout_seconds
                )
            )
    if options.exports_to_console:
        exporters.append(ConsoleLogRecordExporter())
    return exporters
