from collections.abc import Callable
from pathlib import Path

import pytest
from dishka import Provider, Scope
from fastapi import FastAPI

from platform_web import (
    ApplicationBuilder,
    ModuleConfiguration,
    SharedModulesConfiguration,
    add_modules_services,
    configure_modules,
    discover_modules,
    map_modules_endpoints,
)

calls: list[str] = []


class CatalogModule(ModuleConfiguration):
    def add_module_services(self, builder: ApplicationBuilder) -> None:
        calls.append("catalog.services")

    async def configure_module(self, app: FastAPI) -> None:
        calls.append("catalog.configure")

    def map_endpoints(self, app: FastAPI) -> None:
        calls.append("catalog.map")


class SharedModule(SharedModulesConfiguration):
    def add_module_services(self, builder: ApplicationBuilder) -> None:
        calls.append("shared.services")

    async def configure_module(self, app: FastAPI) -> None:
        calls.append("shared.configure")

    def map_endpoints(self, app: FastAPI) -> None:
        calls.append("shared.map")


@pytest.fixture(autouse=True)
def reset_calls() -> None:
    calls.clear()


async def should_run_shared_modules_first_when_composing_modules() -> None:
    modules = [CatalogModule(), SharedModule()]
    app = FastAPI()

    add_modules_services(ApplicationBuilder(app), modules)
    await configure_modules(app, modules)
    map_modules_endpoints(app, modules)

    assert calls == [
        "shared.services",
        "catalog.services",
        "shared.configure",
        "catalog.configure",
        "shared.map",
        "catalog.map",
    ]


def should_build_container_once_when_providers_were_added() -> None:
    builder = ApplicationBuilder(FastAPI())
    builder.add_providers(Provider(scope=Scope.APP))

    container = builder.build_container()

    assert builder.build_container() is container


async def should_reject_new_providers_when_container_is_built() -> None:
    builder = ApplicationBuilder(FastAPI())
    builder.build_container()

    with pytest.raises(RuntimeError, match="after the container is built"):
        builder.add_providers(Provider())

    await builder.close()
    assert builder.container is None


def should_discover_modules_when_package_is_scanned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write_package: Callable[..., None]
) -> None:
    write_package(
        tmp_path,
        "discover_modules_pkg",
        {
            "orders.py": (
                "from platform_web import ModuleConfiguration\n"
                "class OrdersModule(ModuleConfiguration):\n"
                "    def add_module_services(self, builder): ...\n"
                "    def map_endpoints(self, app): ...\n"
            ),
        },
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    modules = discover_modules("discover_modules_pkg")

    assert [type(module).__name__ for module in modules] == ["OrdersModule"]
