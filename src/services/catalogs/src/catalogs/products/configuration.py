"""Product module dependency and handler registration."""

from dishka import Provider, Scope, provide
from fastapi import FastAPI

from catalogs import products
from catalogs.products.features.creating_product.v1.create_product import (
    CreateProductHandler,
    CreateProductValidator,
)
from catalogs.products.features.creating_product.v1.events.domain.product_created_view_handler import (
    ProductCreatedViewHandler,
)
from catalogs.products.features.debiting_product_stock.v1.debit_product_stock import (
    DebitProductStockHandler,
)
from catalogs.products.features.getting_product_by_id.v1.get_product_by_id import (
    GetProductByIdHandler,
)
from catalogs.products.features.getting_products_view.v1.get_products_view import (
    GetProductsViewHandler,
)
from catalogs.products.features.listing_products.v1.list_products import ListProductsHandler
from catalogs.products.features.replenishing_product_stock.v1.replenish_product_stock import (
    ReplenishProductStockHandler,
)
from catalogs.products.features.updating_product.v1.update_product import UpdateProductHandler
from platform_core.event_bus import EventHandlerRegistry
from platform_core.mediator import register_handlers_from_package
from platform_validation import Validator
from platform_web import discover_endpoints, map_minimal_endpoints

PRODUCT_VALIDATORS: tuple[type[Validator], ...] = (CreateProductValidator,)


class ProductsProvider(Provider):
    get_product_by_id_handler = provide(GetProductByIdHandler, scope=Scope.REQUEST)
    list_products_handler = provide(ListProductsHandler, scope=Scope.REQUEST)
    get_products_view_handler = provide(GetProductsViewHandler, scope=Scope.REQUEST)
    create_product_handler = provide(CreateProductHandler, scope=Scope.REQUEST)
    update_product_handler = provide(UpdateProductHandler, scope=Scope.REQUEST)
    debit_product_stock_handler = provide(DebitProductStockHandler, scope=Scope.REQUEST)
    replenish_product_stock_handler = provide(ReplenishProductStockHandler, scope=Scope.REQUEST)
    product_created_view_handler = provide(ProductCreatedViewHandler, scope=Scope.REQUEST)


def register_product_handlers(event_handlers: EventHandlerRegistry) -> None:
    # Runs on every app build so handlers survive a mediator registry reset between test sessions.
    register_handlers_from_package(products)
    event_handlers.register(ProductCreatedViewHandler)


def map_products_module_endpoints(app: FastAPI) -> None:
    map_minimal_endpoints(app, discover_endpoints("catalogs.products.features"))
