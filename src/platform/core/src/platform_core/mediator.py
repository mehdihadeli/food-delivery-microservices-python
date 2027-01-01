"""Mediator integration: sends requests through mediatr using resolver-provided instances."""

import importlib
import inspect
import pkgutil
from types import ModuleType
from typing import Any, cast

from mediatr import Mediator, __behaviors__, __handlers__, find_behaviors

from platform_abstractions.commands import Command
from platform_abstractions.queries import Query
from platform_core.resolver import DependencyResolver

# `handle(self, request)` has the instance plus the request parameter.
_MIN_HANDLE_PARAMETERS = 2


def register_handlers(*handler_types: type) -> None:
    """Registers request handlers with mediatr (one handler per request type).

    A handler is a class with `async def handle(self, request: SomeRequest)`.
    """
    for handler_type in handler_types:
        Mediator.register_handler(handler_type)


def register_handlers_from_package(package: ModuleType) -> None:
    """Registers every concrete request handler in `package` and its submodules.

    A request handler is a concrete class whose `handle` method takes a `Command` or `Query`
    as its second parameter. Event handlers and other classes are skipped. Only real class
    annotations are read, so a string (postponed) annotation is not detected.

    Raises:
        ValueError: If a different handler is already registered for the same request type.
    """
    for module_info in pkgutil.walk_packages(package.__path__, prefix=f"{package.__name__}."):
        module = importlib.import_module(module_info.name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            request_type = _request_type_of(cls)
            if request_type is not None:
                _register_request_handler(cls, request_type)


def _request_type_of(cls: type) -> type | None:
    """Returns the `Command` or `Query` type a handler class accepts, or `None` if it is not one."""
    if inspect.isabstract(cls):
        return None
    handle = getattr(cls, "handle", None)
    if not inspect.isfunction(handle):
        return None
    parameters = list(inspect.signature(handle).parameters.values())
    if len(parameters) < _MIN_HANDLE_PARAMETERS:
        return None
    annotation = parameters[1].annotation
    if inspect.isclass(annotation) and issubclass(annotation, (Command, Query)):
        return annotation
    return None


def _register_request_handler(handler: type, request_type: type) -> None:
    """Registers `handler` for `request_type`, rejecting a different handler for the same request.

    mediatr keeps the first registration silently, so a conflict is raised here instead of
    letting one handler quietly shadow another.
    """
    registered: type | None = __handlers__.get(request_type)
    if registered is None:
        Mediator.register_handler(handler)
    elif registered is not handler:
        message = (
            f"{request_type.__qualname__} already has handler {registered.__qualname__}; "
            f"cannot register {handler.__qualname__}"
        )
        raise ValueError(message)


def register_behaviors(*behavior_types: type) -> None:
    """Registers pipeline behaviors in the given order.

    Behaviors annotated with `Any` apply to every request and run before behaviors bound to a
    specific request marker (for example `TxRequest`). Within each group, registration order
    is execution order, outermost first.
    """
    for behavior_type in behavior_types:
        Mediator.register_behavior(behavior_type)


def reset_mediator_registry() -> None:
    """Clears mediatr's process-wide handler and behavior registries (for tests)."""
    __handlers__.clear()
    __behaviors__.clear()


class ScopedMediator:
    """Sends requests through mediatr, creating handlers and behaviors via a `DependencyResolver`.

    mediatr instantiates handlers with no arguments, so every class a request needs is
    resolved first (asynchronously, from the request scope) and handed back through
    mediatr's synchronous `handler_class_manager` hook.
    """

    def __init__(self, resolver: DependencyResolver) -> None:
        self._resolver = resolver

    async def send[TResponse](self, request: Command[TResponse] | Query[TResponse]) -> TResponse:
        handler = __handlers__.get(type(request)) or __handlers__.get(type(request).__name__)
        candidates: list[Any] = [handler, *find_behaviors(request)]
        # Plain functions are passed to mediatr as they are; only classes need resolving.
        classes = dict.fromkeys(c for c in candidates if inspect.isclass(c))
        instances: dict[type, object] = {cls: await self._resolver.resolve(cls) for cls in classes}

        def resolve(handler_class: type, *_args: object) -> object:
            return instances[handler_class]

        # mediatr annotates send_async as returning Awaitable, but awaiting it yields TResponse.
        mediator = Mediator(handler_class_manager=resolve)
        return cast("TResponse", await mediator.send_async(cast("Any", request)))


class MediatorCommandBus:
    """`CommandBus` implementation backed by `ScopedMediator`."""

    def __init__(self, mediator: ScopedMediator) -> None:
        self._mediator = mediator

    async def send[TResponse](self, command: Command[TResponse]) -> TResponse:
        return await self._mediator.send(command)


class MediatorQueryBus:
    """`QueryBus` implementation backed by `ScopedMediator`."""

    def __init__(self, mediator: ScopedMediator) -> None:
        self._mediator = mediator

    async def send[TResponse](self, query: Query[TResponse]) -> TResponse:
        return await self._mediator.send(query)
