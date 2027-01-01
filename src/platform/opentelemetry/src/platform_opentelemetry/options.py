"""Telemetry settings, bindable from environment variables with ``__`` for nesting.

Examples: ``TELEMETRY_SERVICE_NAME=catalogs``, ``TELEMETRY_USE_CONSOLE_EXPORTER=true`` and
``TELEMETRY_OTLP__ENDPOINT=http://otel-collector:4317``. The standard
``OTEL_EXPORTER_OTLP_ENDPOINT`` variable is honoured when no endpoint is configured explicitly.
"""

import os
import socket
from enum import StrEnum

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

OTLP_ENDPOINT_ENV = "OTEL_EXPORTER_OTLP_ENDPOINT"
DEFAULT_GRPC_ENDPOINT = "http://localhost:4317"
DEFAULT_HTTP_ENDPOINT = "http://localhost:4318"
TEST_ENVIRONMENTS = frozenset({"test", "testing"})


class OtlpProtocol(StrEnum):
    GRPC = "grpc"
    HTTP_PROTOBUF = "http/protobuf"


class OtlpExporterOptions(BaseModel):
    """Export to an OpenTelemetry Collector (or any OTLP receiver)."""

    enabled: bool = Field(default=True, description="Send telemetry over OTLP.")
    protocol: OtlpProtocol = Field(default=OtlpProtocol.GRPC, description="OTLP transport.")
    endpoint: str | None = Field(
        default=None,
        description=(
            "Collector base URL. Falls back to OTEL_EXPORTER_OTLP_ENDPOINT, then to "
            "http://localhost:4317 (gRPC) or http://localhost:4318 (HTTP)."
        ),
    )
    timeout_seconds: float = Field(default=10, gt=0, description="Per-export timeout.")


class OpenTelemetryOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TELEMETRY_", env_nested_delimiter="__")

    enabled: bool = Field(default=True, description="Master switch; false disables everything.")
    service_name: str | None = Field(
        default=None, description="service.name; defaults to 'unknown-service'."
    )
    service_version: str = Field(default="unknown", description="service.version resource value.")
    service_instance_id: str | None = Field(
        default=None, description="service.instance.id; defaults to the machine name."
    )
    environment: str = Field(
        default="development",
        description="Deployment environment; exporters are skipped for 'test'.",
    )
    instrumentation_name: str = Field(
        default="platform", description="Meter and tracer name for application telemetry."
    )
    use_console_exporter: bool = Field(
        default=False, description="Also print spans, metrics and logs to the console."
    )
    otlp: OtlpExporterOptions = Field(default_factory=OtlpExporterOptions)
    trace_sample_ratio: float = Field(
        default=1.0, ge=0, le=1, description="Share of new traces that are recorded."
    )
    metric_export_interval_seconds: float = Field(
        default=60, gt=0, description="How often metrics are pushed."
    )
    log_level: int = Field(default=20, ge=0, description="Minimum level sent to the log pipeline.")
    fix_http_route: bool = Field(
        default=True,
        description="Name server spans '<METHOD> <path>' and set http.route to the literal path.",
    )
    excluded_urls: list[str] = Field(
        default_factory=lambda: ["/health", "/alive"],
        description="URL regexes that are not traced (health probes).",
    )

    @property
    def is_test(self) -> bool:
        return self.environment.lower() in TEST_ENVIRONMENTS

    @property
    def resolved_service_name(self) -> str:
        return self.service_name or "unknown-service"

    @property
    def resolved_instance_id(self) -> str:
        return self.service_instance_id or socket.gethostname()

    @property
    def exports_over_otlp(self) -> bool:
        return self.enabled and self.otlp.enabled and not self.is_test

    @property
    def exports_to_console(self) -> bool:
        return self.enabled and self.use_console_exporter and not self.is_test

    def resolved_otlp_endpoint(self) -> str:
        """Collector base URL, in precedence: explicit, standard env variable, protocol default."""
        if self.otlp.endpoint:
            return self.otlp.endpoint
        from_env = os.environ.get(OTLP_ENDPOINT_ENV, "").strip()
        if from_env:
            return from_env
        if self.otlp.protocol is OtlpProtocol.GRPC:
            return DEFAULT_GRPC_ENDPOINT
        return DEFAULT_HTTP_ENDPOINT
