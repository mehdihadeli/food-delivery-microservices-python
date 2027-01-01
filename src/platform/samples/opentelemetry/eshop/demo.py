"""Traces a checkout with nested spans and records an order metric, all in memory."""

from logging import getLogger

from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from platform_opentelemetry import OpenTelemetryOptions, OtlpExporterOptions, configure_telemetry

logger = getLogger(__name__)


def run_demo() -> None:
    span_exporter = InMemorySpanExporter()
    metric_reader = InMemoryMetricReader()
    options = OpenTelemetryOptions(
        service_name="orders",
        environment="development",
        instrumentation_name="eshop.orders",
        otlp=OtlpExporterOptions(enabled=False),
    )
    # install_global=False keeps the demo from claiming the process-wide providers.
    handle = configure_telemetry(
        options,
        span_processors=[SimpleSpanProcessor(span_exporter)],
        metric_readers=[metric_reader],
        install_global=False,
    )

    tracer = handle.tracer()
    orders_placed = handle.meter().create_counter(
        "orders.placed", unit="{order}", description="Orders accepted by the e-shop"
    )
    with tracer.start_as_current_span("place-order") as order_span:
        order_span.set_attribute("order.restaurant_id", "pizza-palace")
        with tracer.start_as_current_span("charge-payment") as payment_span:
            payment_span.set_attribute("payment.provider", "fake-gateway")
        orders_placed.add(1, {"restaurant_id": "pizza-palace"})

    handle.force_flush()

    print(f"service.name={handle.resource.attributes['service.name']}")  # noqa: T201
    spans = span_exporter.get_finished_spans()
    span_names = {span.context.span_id: span.name for span in spans}
    for span in spans:
        parent_name = span_names.get(span.parent.span_id) if span.parent else None
        print(f"span {span.name} parent={parent_name}")  # noqa: T201

    metrics_data = metric_reader.get_metrics_data()
    if metrics_data is not None:
        for resource_metrics in metrics_data.resource_metrics:
            for scope_metrics in resource_metrics.scope_metrics:
                for metric in scope_metrics.metrics:
                    for point in metric.data.data_points:
                        print(f"metric {metric.name}={point.value}")  # noqa: T201

    handle.shutdown()
    logger.info("OpenTelemetry demo finished")
