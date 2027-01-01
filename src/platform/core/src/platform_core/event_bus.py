"""In-process event dispatch: handler registry and the internal event bus."""

import asyncio
import inspect
from collections.abc import Iterable
from logging import getLogger
from typing import get_args, get_origin, get_type_hints

from platform_abstractions.events import EventHandler
from platform_core.events import DomainNotificationEventWrapper
from platform_core.resolver import DependencyResolver

logger = getLogger(__name__)

type HandlerKey = type | tuple[type, type]
"""A handled event class, or `(WrapperClass, WrappedClass)` for `Wrapper[Wrapped]` handlers."""

_WRAPPER_TYPES: tuple[type, ...] = (DomainNotificationEventWrapper,)


def _handled_key(handler_type: type) -> HandlerKey:
    handle = getattr(handler_type, "handle", None)
    if handle is None:
        message = f"{handler_type.__name__} has no handle method."
        raise TypeError(message)
    parameters = list(inspect.signature(handle).parameters)
    if len(parameters) < 2:  # noqa: PLR2004 - self + event
        message = f"{handler_type.__name__}.handle must accept the event as its first argument."
        raise TypeError(message)
    annotation = get_type_hints(handle).get(parameters[1])
    if annotation is None:
        message = f"{handler_type.__name__}.handle must annotate its event parameter."
        raise TypeError(message)
    origin = get_origin(annotation)
    if origin is not None:
        arguments = get_args(annotation)
        if origin in _WRAPPER_TYPES and len(arguments) == 1 and isinstance(arguments[0], type):
            return (origin, arguments[0])
        return origin
    if not isinstance(annotation, type):
        message = f"{handler_type.__name__}.handle event annotation must be a class."
        raise TypeError(message)
    return annotation


def _matches(key: HandlerKey, event: object) -> bool:
    try:
        if isinstance(key, tuple):
            wrapper_type, inner_type = key
            if not isinstance(event, wrapper_type):
                return False
            return isinstance(getattr(event, "domain_event", None), inner_type)
        return isinstance(event, key)
    except TypeError:
        # Non-runtime-checkable protocols cannot be used with isinstance.
        return False


class EventHandlerRegistry:
    """Remembers which handler classes handle which events, in registration order.

    A handler is selected for an event when the event is an instance of the annotated type, so
    handlers for a base class also receive subclasses.
    """

    def __init__(self) -> None:
        self._entries: list[tuple[HandlerKey, type[EventHandler]]] = []

    def register(self, handler_type: type[EventHandler]) -> None:
        entry = (_handled_key(handler_type), handler_type)
        if entry not in self._entries:
            self._entries.append(entry)

    def register_all(self, handler_types: Iterable[type[EventHandler]]) -> None:
        for handler_type in handler_types:
            self.register(handler_type)

    def handlers_for(self, event: object) -> list[type[EventHandler]]:
        return [handler for key, handler in self._entries if _matches(key, event)]


class DefaultInternalEventBus:
    """Publishes events to registered in-process handlers.

    Handlers run sequentially in registration order (they may share one database session) and
    each is retried `retry_count` extra times before the failure is raised to the publisher.
    """

    def __init__(
        self,
        *,
        resolver: DependencyResolver,
        registry: EventHandlerRegistry,
        retry_count: int = 2,
        retry_delay_seconds: float = 0.0,
    ) -> None:
        self._resolver = resolver
        self._registry = registry
        self._retry_count = retry_count
        self._retry_delay_seconds = retry_delay_seconds

    async def publish(self, event: object) -> None:
        for handler_type in self._registry.handlers_for(event):
            await self._run_with_retry(handler_type, event)

    async def publish_many(self, events: Iterable[object]) -> None:
        for event in events:
            await self.publish(event)

    async def _run_with_retry(self, handler_type: type[EventHandler], event: object) -> None:
        attempt = 0
        while True:
            try:
                handler = await self._resolver.resolve(handler_type)
                await handler.handle(event)
            except Exception:
                if attempt >= self._retry_count:
                    logger.exception(
                        "Handler %s failed for %s after %d attempt(s)",
                        handler_type.__name__,
                        type(event).__name__,
                        attempt + 1,
                    )
                    raise
                attempt += 1
                logger.warning(
                    "Handler %s failed for %s, retrying (%d/%d)",
                    handler_type.__name__,
                    type(event).__name__,
                    attempt,
                    self._retry_count,
                    exc_info=True,
                )
                if self._retry_delay_seconds > 0:
                    await asyncio.sleep(self._retry_delay_seconds * attempt)
            else:
                return
