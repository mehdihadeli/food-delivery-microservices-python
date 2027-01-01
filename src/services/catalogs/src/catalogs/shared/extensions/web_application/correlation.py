"""Correlation id middleware for HTTP requests.

Reuses a valid ``X-Correlation-ID`` request header or generates one, binds it for
the request so published messages carry it, echoes it on every response and
records it on the active trace span.
"""

from uuid import UUID, uuid4

from opentelemetry import trace
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from platform_core.messages import use_correlation_id

CORRELATION_ID_HEADER = "X-Correlation-ID"
CORRELATION_ID_SPAN_ATTRIBUTE = "correlation.id"

_HEADER_NAME = CORRELATION_ID_HEADER.lower().encode("latin-1")


class CorrelationIdMiddleware:
    """Pure ASGI middleware so the header is set on streamed and error responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        correlation_id = _read_correlation_id(scope)

        async def send_with_correlation_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[CORRELATION_ID_HEADER] = str(correlation_id)
                # The inner application runs inside the request span, so it is active here.
                trace.get_current_span().set_attribute(
                    CORRELATION_ID_SPAN_ATTRIBUTE, str(correlation_id)
                )
            await send(message)

        with use_correlation_id(correlation_id):
            await self.app(scope, receive, send_with_correlation_id)


def _read_correlation_id(scope: Scope) -> UUID:
    """Return the inbound correlation id, or a new one when it is missing or malformed.

    Malformed values are replaced rather than echoed so arbitrary client text never
    reaches logs, traces or message headers.
    """
    for name, value in scope.get("headers", []):
        if name == _HEADER_NAME:
            try:
                return UUID(value.decode("latin-1"))
            except ValueError:
                break
    return uuid4()
