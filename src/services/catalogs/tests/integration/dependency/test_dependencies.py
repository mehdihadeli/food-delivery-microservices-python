import importlib
import inspect
import pkgutil
from types import ModuleType

import catalogs
from catalogs.brands.contracts import BrandChecker
from catalogs.categories.contracts import CategoryChecker
from catalogs.products.features.creating_product.v1.create_product import CreateProductHandler
from catalogs.products.features.creating_product.v1.events.domain.product_created_view_handler import (  # noqa: E501
    ProductCreatedViewHandler,
)
from catalogs.products.features.getting_product_by_id.v1.get_product_by_id import (
    GetProductByIdHandler,
)
from catalogs.suppliers.contracts import SupplierChecker
from platform_abstractions.commands import CommandBus
from platform_abstractions.events import DomainEventPublisher
from platform_abstractions.queries import QueryBus
from platform_testing.shared_fixture import SharedFixture


def _catalogs_modules() -> list[ModuleType]:
    modules: list[ModuleType] = [catalogs]
    for module_info in pkgutil.walk_packages(catalogs.__path__, prefix="catalogs."):
        # Alembic environment modules execute migration context on import and are not app code.
        if "migration" in module_info.name:
            continue
        modules.append(importlib.import_module(module_info.name))
    return modules


def _catalogs_handler_types() -> set[type]:
    handler_types: set[type] = set()
    for module in _catalogs_modules():
        for _, member in inspect.getmembers(module, inspect.isclass):
            if member.__module__.startswith("catalogs.") and member.__name__.endswith("Handler"):
                handler_types.add(member)
    return handler_types


async def should_resolve_every_catalogs_handler_when_application_starts(
    shared_fixture: SharedFixture,
) -> None:
    handler_types = _catalogs_handler_types()
    assert {CreateProductHandler, GetProductByIdHandler, ProductCreatedViewHandler} <= handler_types

    async with shared_fixture.factory.container() as scope:
        for handler_type in sorted(handler_types, key=lambda cls: cls.__qualname__):
            assert await scope.get(handler_type) is not None, handler_type.__qualname__


async def should_resolve_catalog_dependencies_when_application_starts(
    shared_fixture: SharedFixture,
) -> None:
    async with shared_fixture.factory.container() as scope:
        for dependency in (
            BrandChecker,
            CategoryChecker,
            SupplierChecker,
            CommandBus,
            QueryBus,
            DomainEventPublisher,
        ):
            assert await scope.get(dependency) is not None
