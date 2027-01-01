"""Span processors."""

from opentelemetry.context import Context
from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor
from opentelemetry.trace import SpanKind


class FixHttpRouteSpanProcessor(SpanProcessor):
    """Names server spans ``<METHOD> <path>`` and records the literal path as ``http.route``.

    Mirrors the .NET ``FixHttpRouteProcessor`` so traces show concrete URLs rather than route
    templates. The path is taken from the attributes present when the span starts.
    """

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:  # noqa: ARG002
        if span.kind is not SpanKind.SERVER:
            return
        attributes = span.attributes or {}
        method = attributes.get("http.request.method") or attributes.get("http.method")
        path = attributes.get("url.path")
        if path is None:
            target = attributes.get("http.target")
            path = str(target).split("?", 1)[0] if target is not None else None
        if method is None or path is None:
            return
        display_name = f"{method} {path}"
        span.update_name(display_name)
        span.set_attribute("http.route", str(path))
        span.set_attribute("name", display_name)
        span.set_attribute("request.name", display_name)

    def on_end(self, span: ReadableSpan) -> None:  # noqa: ARG002
        return

    def shutdown(self) -> None:
        return

    def force_flush(self, timeout_millis: int = 30000) -> bool:  # noqa: ARG002
        return True
