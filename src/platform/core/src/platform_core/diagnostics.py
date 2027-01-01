"""OpenTelemetry helpers: telemetry tags and a runner that wraps work in a span."""

from collections.abc import Awaitable, Callable, Mapping
from logging import getLogger

from opentelemetry import trace
from opentelemetry.trace import Span, SpanKind, Status, StatusCode, Tracer

logger = getLogger(__name__)

INSTRUMENTATION_NAME = "platform.core"


class TelemetryTags:
    """Attribute keys used on spans and metrics."""

    REQUEST_NAME = "app.request.name"
    REQUEST_KIND = "app.request.kind"
    MESSAGE_ID = "app.message.id"
    MESSAGE_TYPE = "app.message.type"
    CORRELATION_ID = "app.correlation.id"
    DB_QUERY = "app.db.query"
    CACHE_KEY = "app.cache.key"
    CACHE_HIT = "app.cache.hit"


class ActivityRunner:
    """Runs awaitables inside a span, recording exceptions and the error status on failure."""

    def __init__(self, tracer: Tracer | None = None) -> None:
        self._tracer = tracer or trace.get_tracer(INSTRUMENTATION_NAME)

    async def execute[T](
        self,
        name: str,
        action: Callable[[Span], Awaitable[T]],
        *,
        kind: SpanKind = SpanKind.INTERNAL,
        attributes: Mapping[str, str | int | bool] | None = None,
    ) -> T:
        with self._tracer.start_as_current_span(
            name,
            kind=kind,
            attributes=dict(attributes or {}),
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                return await action(span)
            except Exception as exception:
                span.record_exception(exception)
                span.set_status(Status(StatusCode.ERROR, str(exception)))
                raise
