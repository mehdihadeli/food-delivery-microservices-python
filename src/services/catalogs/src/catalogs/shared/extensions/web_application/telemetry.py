"""OpenTelemetry wiring for the Catalogs web application."""

from fastapi import FastAPI

from platform_opentelemetry import (
    OpenTelemetryOptions,
    TelemetryHandle,
    configure_telemetry,
    instrument_fastapi,
    instrument_libraries,
    uninstrument_fastapi,
    uninstrument_libraries,
)

CATALOGS_SERVICE_NAME = "catalogs"


def telemetry_options() -> OpenTelemetryOptions:
    """Read ``TELEMETRY_*`` settings, defaulting the service name to ``catalogs``."""
    options = OpenTelemetryOptions()
    if options.service_name is None:
        return options.model_copy(update={"service_name": CATALOGS_SERVICE_NAME})
    return options


def use_telemetry(app: FastAPI, options: OpenTelemetryOptions) -> TelemetryHandle:
    """Configure providers and instrument FastAPI and client libraries."""
    handle = configure_telemetry(options)
    instrument_fastapi(app, handle)
    instrument_libraries(handle)
    return handle


def shutdown_telemetry(app: FastAPI, handle: TelemetryHandle) -> None:
    """Remove instrumentation and flush pending telemetry before exporters close."""
    uninstrument_libraries()
    uninstrument_fastapi(app)
    handle.force_flush()
    handle.shutdown()
