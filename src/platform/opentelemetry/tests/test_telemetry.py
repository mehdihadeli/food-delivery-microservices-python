import logging

from opentelemetry.sdk.logs.export import InMemoryLogRecordExporter
from opentelemetry.sdk.metrics.export import HistogramDataPoint, InMemoryMetricReader
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from platform_opentelemetry import (
    HTTP_DURATION_BOUNDARIES_SECONDS,
    OpenTelemetryOptions,
    TelemetryHandle,
    configure_telemetry,
    current_user_id,
    use_user_id,
)


def should_export_spans_with_service_resource_when_span_ends(
    handle: TelemetryHandle, span_exporter: InMemorySpanExporter
) -> None:
    with handle.tracer().start_as_current_span("work"):
        pass

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "work"
    assert span.resource.attributes["service.name"] == "catalogs"
    assert span.resource.attributes["service.version"] == "1.2.3"


def should_name_server_span_after_method_and_path_when_route_fix_is_enabled(
    handle: TelemetryHandle, span_exporter: InMemorySpanExporter
) -> None:
    attributes = {"http.request.method": "GET", "url.path": "/products/42"}
    with handle.tracer().start_as_current_span(
        "GET /products/{id}", kind=SpanKind.SERVER, attributes=attributes
    ):
        pass

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "GET /products/42"
    assert span.attributes is not None
    assert span.attributes["http.route"] == "/products/42"
    assert span.attributes["request.name"] == "GET /products/42"


def should_read_path_from_target_when_only_legacy_attributes_exist(
    handle: TelemetryHandle, span_exporter: InMemorySpanExporter
) -> None:
    attributes = {"http.method": "POST", "http.target": "/orders?x=1"}
    with handle.tracer().start_as_current_span("POST", kind=SpanKind.SERVER, attributes=attributes):
        pass

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "POST /orders"


def should_keep_span_name_when_span_is_not_a_server_span(
    handle: TelemetryHandle, span_exporter: InMemorySpanExporter
) -> None:
    attributes = {"http.request.method": "GET", "url.path": "/x"}
    with handle.tracer().start_as_current_span(
        "client call", kind=SpanKind.CLIENT, attributes=attributes
    ):
        pass

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "client call"


def should_keep_span_name_when_route_fix_is_disabled(span_exporter: InMemorySpanExporter) -> None:
    options = OpenTelemetryOptions(environment="test", fix_http_route=False)
    handle = configure_telemetry(
        options, span_processors=[SimpleSpanProcessor(span_exporter)], install_global=False
    )
    attributes = {"http.request.method": "GET", "url.path": "/x"}

    with handle.tracer().start_as_current_span(
        "GET /x/{id}", kind=SpanKind.SERVER, attributes=attributes
    ):
        pass

    (span,) = span_exporter.get_finished_spans()
    assert span.name == "GET /x/{id}"
    handle.shutdown()


def should_drop_spans_when_sample_ratio_is_zero(span_exporter: InMemorySpanExporter) -> None:
    options = OpenTelemetryOptions(environment="test", trace_sample_ratio=0)
    handle = configure_telemetry(
        options, span_processors=[SimpleSpanProcessor(span_exporter)], install_global=False
    )

    with handle.tracer().start_as_current_span("dropped"):
        pass

    assert span_exporter.get_finished_spans() == ()
    handle.shutdown()


def should_use_http_buckets_when_recording_server_duration(
    handle: TelemetryHandle, metric_reader: InMemoryMetricReader
) -> None:
    histogram = handle.meter().create_histogram("http.server.request.duration", unit="s")
    histogram.record(0.2)

    data = metric_reader.get_metrics_data()

    assert data is not None
    metric = data.resource_metrics[0].scope_metrics[0].metrics[0]
    point = metric.data.data_points[0]
    assert isinstance(point, HistogramDataPoint)
    assert tuple(point.explicit_bounds) == HTTP_DURATION_BOUNDARIES_SECONDS


def should_use_millisecond_buckets_when_legacy_duration_instrument_is_used(
    handle: TelemetryHandle, metric_reader: InMemoryMetricReader
) -> None:
    histogram = handle.meter().create_histogram("http.server.duration", unit="ms")
    histogram.record(200)

    data = metric_reader.get_metrics_data()

    assert data is not None
    point = data.resource_metrics[0].scope_metrics[0].metrics[0].data.data_points[0]
    assert isinstance(point, HistogramDataPoint)
    assert point.explicit_bounds[-1] == 10_000


def should_export_log_with_enrichment_when_application_logs(
    handle: TelemetryHandle,
    app_logger: logging.Logger,
    log_exporter: InMemoryLogRecordExporter,
) -> None:
    app_logger.warning("stock is low for %s", "milk")

    (record,) = log_exporter.get_finished_logs()
    log = record.log_record
    assert log.body == "stock is low for milk"
    assert log.severity_text == "WARN"
    assert log.attributes is not None
    assert log.attributes["MachineName"]
    assert "UserId" not in log.attributes


def should_add_user_id_when_user_is_bound(
    handle: TelemetryHandle,
    app_logger: logging.Logger,
    log_exporter: InMemoryLogRecordExporter,
) -> None:
    with use_user_id("user-7"):
        assert current_user_id() == "user-7"
        app_logger.info("placed order")
    assert current_user_id() is None

    (record,) = log_exporter.get_finished_logs()
    assert record.log_record.attributes is not None
    assert record.log_record.attributes["UserId"] == "user-7"


def should_correlate_log_with_trace_when_logged_inside_span(
    handle: TelemetryHandle,
    app_logger: logging.Logger,
    log_exporter: InMemoryLogRecordExporter,
    span_exporter: InMemorySpanExporter,
) -> None:
    with handle.tracer().start_as_current_span("work"):
        app_logger.info("inside")

    (span,) = span_exporter.get_finished_spans()
    (record,) = log_exporter.get_finished_logs()
    assert span.context is not None
    assert record.log_record.trace_id == span.context.trace_id
    assert record.log_record.span_id == span.context.span_id


def should_respect_log_level_when_record_is_below_threshold(
    handle: TelemetryHandle,
    app_logger: logging.Logger,
    log_exporter: InMemoryLogRecordExporter,
) -> None:
    app_logger.debug("too detailed")

    assert log_exporter.get_finished_logs() == ()


def should_stop_exporting_logs_when_handle_is_shut_down(
    handle: TelemetryHandle,
    app_logger: logging.Logger,
) -> None:
    assert handle.log_handler in app_logger.handlers

    handle.shutdown()

    assert handle.log_handler not in app_logger.handlers
