"""Read projections: build read models from the events of every stream."""

from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from logging import getLogger
from typing import Any

from platform_abstractions.messages import StreamEventEnvelope
from platform_abstractions.persistence import ReadProjection

logger = getLogger(__name__)

_PROJECTS = "__projects_event_type__"

ProjectionScope = Callable[[], AbstractAsyncContextManager[Sequence[ReadProjection]]]
"""Opens a unit of work (for example a DI request scope) and yields the projections inside it."""


def projects[F: Callable[..., Any]](event_type: type) -> Callable[[F], F]:
    """Marks an async method of a `ReadProjectionBase` as the handler of `event_type`."""

    def decorator(method: F) -> F:
        setattr(method, _PROJECTS, event_type)
        return method

    return decorator


class ReadProjectionBase:
    """Routes each event to the method decorated with `@projects(EventType)`.

    Events without a handler are ignored, so one projection can follow a subset of the stream.

    Example:
        class OrderSummaries(ReadProjectionBase):
            @projects(OrderPlaced)
            async def on_placed(self, event: OrderPlaced) -> None: ...
    """

    _handlers: dict[type, str]

    def __init_subclass__(cls, **kwargs: Any) -> None:  # noqa: ANN401 - forwards to super
        super().__init_subclass__(**kwargs)
        handlers = dict(getattr(cls, "_handlers", {}))
        for name, member in vars(cls).items():
            event_type = getattr(member, _PROJECTS, None)
            if event_type is not None:
                handlers[event_type] = name
        cls._handlers = handlers

    async def project(self, envelope: StreamEventEnvelope[object]) -> None:
        for candidate in type(envelope.data).__mro__:
            name = self._handlers.get(candidate)
            if name is not None:
                await getattr(self, name)(envelope.data)
                return


class DefaultReadProjectionPublisher:
    """Gives a stream event to every projection of a fresh scope.

    A scope per event keeps scoped resources such as database sessions short lived and
    isolated between events.
    """

    def __init__(self, scope: ProjectionScope) -> None:
        self._scope = scope

    async def publish(self, envelope: StreamEventEnvelope[object]) -> None:
        async with self._scope() as projections:
            for projection in projections:
                await projection.project(envelope)


def static_projections(projections: Sequence[ReadProjection]) -> ProjectionScope:
    """A scope that always yields the same projection instances."""

    @asynccontextmanager
    async def scope() -> AsyncGenerator[Sequence[ReadProjection]]:
        yield projections

    return scope
