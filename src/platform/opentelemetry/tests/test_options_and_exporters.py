import pytest

from platform_opentelemetry import (
    OpenTelemetryOptions,
    OtlpProtocol,
    build_resource,
    create_log_exporters,
    create_metric_exporters,
    create_span_exporters,
)


def should_use_expected_defaults_when_nothing_is_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)

    options = OpenTelemetryOptions()

    assert options.enabled
    assert options.otlp.enabled
    assert options.otlp.protocol is OtlpProtocol.GRPC
    assert not options.use_console_exporter
    assert options.resolved_otlp_endpoint() == "http://localhost:4317"
    assert options.excluded_urls == ["/health", "/alive"]
    assert options.resolved_service_name == "unknown-service"


def should_bind_nested_settings_when_environment_variables_are_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TELEMETRY_SERVICE_NAME", "orders")
    monkeypatch.setenv("TELEMETRY_USE_CONSOLE_EXPORTER", "true")
    monkeypatch.setenv("TELEMETRY_OTLP__ENDPOINT", "http://otel-collector:4317")
    monkeypatch.setenv("TELEMETRY_OTLP__PROTOCOL", "http/protobuf")

    options = OpenTelemetryOptions()

    assert options.service_name == "orders"
    assert options.use_console_exporter
    assert options.otlp.endpoint == "http://otel-collector:4317"
    assert options.otlp.protocol is OtlpProtocol.HTTP_PROTOBUF


def should_prefer_explicit_endpoint_when_standard_variable_is_also_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://from-env:4317")
    options = OpenTelemetryOptions(otlp={"endpoint": "http://explicit:4317"})

    assert options.resolved_otlp_endpoint() == "http://explicit:4317"


def should_use_standard_variable_when_endpoint_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://from-env:4317")

    assert OpenTelemetryOptions().resolved_otlp_endpoint() == "http://from-env:4317"


def should_default_to_http_port_when_protocol_is_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    options = OpenTelemetryOptions(otlp={"protocol": "http/protobuf"})

    assert options.resolved_otlp_endpoint() == "http://localhost:4318"


def should_skip_every_exporter_when_environment_is_test() -> None:
    options = OpenTelemetryOptions(environment="test", use_console_exporter=True)

    assert create_span_exporters(options) == []
    assert create_metric_exporters(options) == []
    assert create_log_exporters(options) == []


def should_skip_every_exporter_when_telemetry_is_disabled() -> None:
    options = OpenTelemetryOptions(enabled=False, use_console_exporter=True)

    assert create_span_exporters(options) == []
    assert create_log_exporters(options) == []


def should_create_otlp_and_console_exporters_when_both_are_enabled() -> None:
    options = OpenTelemetryOptions(use_console_exporter=True)

    names = [type(exporter).__name__ for exporter in create_span_exporters(options)]

    assert names == ["OTLPSpanExporter", "ConsoleSpanExporter"]
    assert len(create_metric_exporters(options)) == 2
    assert len(create_log_exporters(options)) == 2


def should_create_only_console_exporter_when_otlp_is_disabled() -> None:
    options = OpenTelemetryOptions(use_console_exporter=True, otlp={"enabled": False})

    names = [type(exporter).__name__ for exporter in create_span_exporters(options)]

    assert names == ["ConsoleSpanExporter"]


def should_append_signal_path_when_protocol_is_http() -> None:
    options = OpenTelemetryOptions(
        otlp={"protocol": "http/protobuf", "endpoint": "http://collector:4318/"}
    )

    (exporter,) = create_span_exporters(options)

    assert exporter._endpoint == "http://collector:4318/v1/traces"  # ty: ignore[missing-attribute]  # noqa: SLF001


def should_describe_service_when_building_resource() -> None:
    options = OpenTelemetryOptions(
        service_name="catalogs",
        service_version="2.0.0",
        service_instance_id="pod-1",
        environment="production",
    )

    attributes = build_resource(options).attributes

    assert attributes["service.name"] == "catalogs"
    assert attributes["service.version"] == "2.0.0"
    assert attributes["service.instance.id"] == "pod-1"
    assert attributes["service.environment"] == "production"
    assert attributes["deployment.environment.name"] == "production"
