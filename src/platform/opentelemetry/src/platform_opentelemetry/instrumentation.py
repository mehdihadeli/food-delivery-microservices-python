"""Auto-instrumentation of FastAPI and the client libraries used by the platform packages."""

from logging import getLogger
from typing import Any

from fastapi import FastAPI
from opentelemetry.instrumentation.asyncpg import AsyncPGInstrumentor
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.instrumentor import BaseInstrumentor
from opentelemetry.instrumentation.pymongo import PymongoInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncEngine

from platform_opentelemetry.telemetry import TelemetryHandle

logger = getLogger(__name__)

_LIBRARY_INSTRUMENTORS: tuple[type[BaseInstrumentor], ...] = (
    HTTPXClientInstrumentor,
    RedisInstrumentor,
    PymongoInstrumentor,
    AsyncPGInstrumentor,
)


def instrument_fastapi(app: FastAPI, handle: TelemetryHandle) -> None:
    """Traces requests and records HTTP server metrics, skipping the health probe URLs."""
    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=handle.tracer_provider,
        meter_provider=handle.meter_provider,
        excluded_urls=",".join(handle.options.excluded_urls) or None,
    )


def uninstrument_fastapi(app: FastAPI) -> None:
    FastAPIInstrumentor.uninstrument_app(app)


def instrument_libraries(
    handle: TelemetryHandle, *, engines: tuple[Engine | AsyncEngine, ...] = ()
) -> None:
    """Instruments httpx, redis, pymongo and asyncpg globally, and the given SQLAlchemy engines."""
    provider_arguments: dict[str, Any] = {
        "tracer_provider": handle.tracer_provider,
        "meter_provider": handle.meter_provider,
    }
    for instrumentor in _LIBRARY_INSTRUMENTORS:
        instrumentor().instrument(**provider_arguments)
    for engine in engines:
        sync_engine = engine.sync_engine if isinstance(engine, AsyncEngine) else engine
        SQLAlchemyInstrumentor().instrument(engine=sync_engine, **provider_arguments)
    logger.debug("Library instrumentation enabled")


def uninstrument_libraries() -> None:
    for instrumentor in (*_LIBRARY_INSTRUMENTORS, SQLAlchemyInstrumentor):
        instrumentor().uninstrument()
