"""Pipeline behaviors every request passes through.

Register them with `register_behaviors(LoggingBehavior, DiagnosticsBehavior, ...)`. mediatr calls
`handle(request, call_next)`; `call_next()` runs the rest of the pipeline and the handler.
"""

from collections.abc import Awaitable, Callable
from logging import getLogger
from time import perf_counter
from typing import Any

from opentelemetry import metrics

from platform_abstractions.commands import Command
from platform_abstractions.queries import Query
from platform_core.diagnostics import INSTRUMENTATION_NAME, ActivityRunner, TelemetryTags
from platform_core.messages import current_correlation_id

logger = getLogger(__name__)

SLOW_REQUEST_SECONDS = 3.0
"""Requests slower than this are logged at warning level."""


def request_kind(request: object) -> str:
    """Classifies a request as `command`, `query` or `request` for telemetry."""
    if isinstance(request, Command):
        return "command"
    if isinstance(request, Query):
        return "query"
    return "request"


class LoggingBehavior:
    """Logs start, completion time and failures of every request."""

    async def handle(self, request: Any, call_next: Callable[[], Awaitable[Any]]) -> Any:  # noqa: ANN401
        name = type(request).__name__
        logger.info("Handling %s", name)
        started = perf_counter()
        try:
            response = await call_next()
        except Exception:
            logger.exception("Failed handling %s", name)
            raise
        elapsed = perf_counter() - started
        if elapsed > SLOW_REQUEST_SECONDS:
            logger.warning("Slow request %s handled in %.3f s", name, elapsed)
        else:
            logger.info("Handled %s in %.3f s", name, elapsed)
        return response


class DiagnosticsBehavior:
    """Wraps each request in a span and records started/finished/failed counters and duration."""

    def __init__(self, runner: ActivityRunner | None = None) -> None:
        self._runner = runner or ActivityRunner()
        meter = metrics.get_meter(INSTRUMENTATION_NAME)
        self._started = meter.create_counter(
            "app.request.started", unit="{request}", description="Requests started."
        )
        self._finished = meter.create_counter(
            "app.request.finished", unit="{request}", description="Requests completed."
        )
        self._failed = meter.create_counter(
            "app.request.failed", unit="{request}", description="Requests that raised."
        )
        self._duration = meter.create_histogram(
            "app.request.duration", unit="s", description="Request handling time."
        )

    async def handle(self, request: Any, call_next: Callable[[], Awaitable[Any]]) -> Any:  # noqa: ANN401
        kind = request_kind(request)
        name = type(request).__name__
        attributes: dict[str, str | int | bool] = {
            TelemetryTags.REQUEST_NAME: name,
            TelemetryTags.REQUEST_KIND: kind,
        }
        correlation_id = current_correlation_id()
        if correlation_id is not None:
            attributes[TelemetryTags.CORRELATION_ID] = str(correlation_id)

        self._started.add(1, attributes)
        started = perf_counter()

        async def run(_span: object) -> Any:  # noqa: ANN401
            return await call_next()

        try:
            response = await self._runner.execute(f"{kind}.{name}", run, attributes=attributes)
        except Exception:
            self._failed.add(1, attributes)
            raise
        finally:
            self._duration.record(perf_counter() - started, attributes)
        self._finished.add(1, attributes)
        return response
