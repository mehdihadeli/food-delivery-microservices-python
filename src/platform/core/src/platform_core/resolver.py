"""Dependency resolution port used by the mediator and event bus.

The runtime depends on this small protocol instead of a container, so it works with dishka
(`DishkaResolver`), a hand-built registry (`FactoryResolver`) or any other container.
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from dishka import AsyncContainer


class DependencyResolver(Protocol):
    async def resolve[T](self, dependency_type: type[T]) -> T: ...


class DishkaResolver:
    """Resolves dependencies from a dishka container (typically the request container)."""

    def __init__(self, container: AsyncContainer) -> None:
        self._container = container

    async def resolve[T](self, dependency_type: type[T]) -> T:
        return await self._container.get(dependency_type)


class FactoryResolver:
    """Resolves types from explicit factories, falling back to calling the class itself.

    Intended for tests and small tools where full dependency injection is unnecessary.
    """

    def __init__(self, factories: Mapping[type, Callable[[], object]] | None = None) -> None:
        self._factories = dict(factories or {})

    async def resolve[T](self, dependency_type: type[T]) -> T:
        factory = self._factories.get(dependency_type, dependency_type)
        instance = factory()
        if not isinstance(instance, dependency_type):
            message = f"Factory for {dependency_type.__name__} returned {type(instance).__name__}."
            raise TypeError(message)
        return instance
