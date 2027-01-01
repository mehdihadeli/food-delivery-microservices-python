"""OpenTelemetry traces, metrics and logs exported over OTLP and to the console."""

from platform_opentelemetry.enrichment import (
    ApplicationLogEnricher,
    current_user_id,
    use_user_id,
)
from platform_opentelemetry.exporters import (
    create_log_exporters,
    create_metric_exporters,
    create_span_exporters,
)
from platform_opentelemetry.instrumentation import (
    instrument_fastapi,
    instrument_libraries,
    uninstrument_fastapi,
    uninstrument_libraries,
)
from platform_opentelemetry.options import OpenTelemetryOptions, OtlpExporterOptions, OtlpProtocol
from platform_opentelemetry.processors import FixHttpRouteSpanProcessor
from platform_opentelemetry.resource import build_resource
from platform_opentelemetry.telemetry import TelemetryHandle, configure_telemetry, telemetry
from platform_opentelemetry.views import (
    HTTP_DURATION_BOUNDARIES_SECONDS,
    http_server_duration_views,
)

__all__ = [
    "HTTP_DURATION_BOUNDARIES_SECONDS",
    "ApplicationLogEnricher",
    "FixHttpRouteSpanProcessor",
    "OpenTelemetryOptions",
    "OtlpExporterOptions",
    "OtlpProtocol",
    "TelemetryHandle",
    "build_resource",
    "configure_telemetry",
    "create_log_exporters",
    "create_metric_exporters",
    "create_span_exporters",
    "current_user_id",
    "http_server_duration_views",
    "instrument_fastapi",
    "instrument_libraries",
    "telemetry",
    "uninstrument_fastapi",
    "uninstrument_libraries",
    "use_user_id",
]
