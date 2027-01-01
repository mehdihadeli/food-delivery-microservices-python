"""Module registration and endpoint mapping for Catalogs.

Each bounded context exposes ``add_<module>_module_services`` and ``map_<module>_module_endpoints``
from its ``configuration.py``. This module wires them together in one place, so the composition
root in ``app.py`` stays short.
"""

from fastapi import FastAPI

from catalogs.brands.configuration import BrandsProvider
from catalogs.categories.configuration import CategoriesProvider
from catalogs.di import CatalogsProvider
from catalogs.products.configuration import (
    ProductsProvider,
    map_products_module_endpoints,
    register_product_handlers,
)
from catalogs.suppliers.configuration import SuppliersProvider, register_supplier_handlers
from platform_core.event_bus import EventHandlerRegistry
from platform_web import ApplicationBuilder


def add_application_services(
    builder: ApplicationBuilder, event_handlers: EventHandlerRegistry
) -> None:
    register_product_handlers(event_handlers)
    register_supplier_handlers(event_handlers)
    builder.add_providers(
        CatalogsProvider(),
        ProductsProvider(),
        BrandsProvider(),
        CategoriesProvider(),
        SuppliersProvider(),
    )


def map_application_endpoints(app: FastAPI) -> None:
    map_products_module_endpoints(app)
