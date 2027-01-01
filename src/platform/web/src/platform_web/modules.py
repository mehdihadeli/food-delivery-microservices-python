"""Module composition: each bounded context contributes services, startup work and endpoints."""

import importlib
import inspect
import pkgutil
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field
from logging import getLogger
from types import ModuleType

from dishka import AsyncContainer, Provider, make_async_container
from dishka.integrations.fastapi import FastapiProvider, setup_dishka
from fastapi import FastAPI

logger = getLogger(__name__)


@dataclass
class ApplicationBuilder:
    """Collects dishka providers before the container is built."""

    app: FastAPI
    providers: list[Provider] = field(default_factory=list)
    container: AsyncContainer | None = None

    def add_providers(self, *providers: Provider) -> None:
        if self.container is not None:
            message = "Providers cannot be added after the container is built."
            raise RuntimeError(message)
        self.providers.extend(providers)

    def build_container(self) -> AsyncContainer:
        """Builds the async container and wires it into FastAPI (request scope per HTTP request)."""
        if self.container is None:
            self.container = make_async_container(*self.providers, FastapiProvider())
            setup_dishka(self.container, self.app)
        return self.container

    async def close(self) -> None:
        if self.container is not None:
            await self.container.close()
            self.container = None


class ModuleConfiguration(ABC):
    """A bounded context (service module); several can share one application."""

    @abstractmethod
    def add_module_services(self, builder: ApplicationBuilder) -> None:
        """Registers the module's providers."""

    async def configure_module(self, app: FastAPI) -> None:  # noqa: B027
        """Startup work such as running migrations or seeding; runs from the lifespan."""

    @abstractmethod
    def map_endpoints(self, app: FastAPI) -> None:
        """Maps the module's routes onto ``app``."""


class SharedModulesConfiguration(ModuleConfiguration):
    """Cross-cutting module; configured before and mapped after the ordinary modules."""


def discover_modules(*packages: ModuleType | str) -> list[ModuleConfiguration]:
    """Instantiates every concrete ``ModuleConfiguration`` found in the packages."""
    modules: list[ModuleConfiguration] = []
    seen: set[type[ModuleConfiguration]] = set()
    for package in packages:
        root = importlib.import_module(package) if isinstance(package, str) else package
        scanned = [root]
        if hasattr(root, "__path__"):
            scanned.extend(
                importlib.import_module(info.name)
                for info in pkgutil.walk_packages(root.__path__, prefix=f"{root.__name__}.")
            )
        for module in scanned:
            for _, candidate in inspect.getmembers(module, inspect.isclass):
                if (
                    issubclass(candidate, ModuleConfiguration)
                    and candidate not in {ModuleConfiguration, SharedModulesConfiguration}
                    and not inspect.isabstract(candidate)
                    and candidate.__module__ == module.__name__
                    and candidate not in seen
                ):
                    seen.add(candidate)
                    modules.append(candidate())
    return modules


def _ordered(modules: Iterable[ModuleConfiguration]) -> list[ModuleConfiguration]:
    items = list(modules)
    shared = [item for item in items if isinstance(item, SharedModulesConfiguration)]
    regular = [item for item in items if not isinstance(item, SharedModulesConfiguration)]
    return [*shared, *regular]


def add_modules_services(
    builder: ApplicationBuilder, modules: Iterable[ModuleConfiguration]
) -> None:
    for module in _ordered(modules):
        logger.debug("Adding services of module %s", type(module).__name__)
        module.add_module_services(builder)


async def configure_modules(app: FastAPI, modules: Iterable[ModuleConfiguration]) -> None:
    """Runs every module's startup configuration (shared modules first)."""
    for module in _ordered(modules):
        logger.debug("Configuring module %s", type(module).__name__)
        await module.configure_module(app)


def map_modules_endpoints(app: FastAPI, modules: Iterable[ModuleConfiguration]) -> None:
    for module in _ordered(modules):
        module.map_endpoints(app)
