import pytest
from dishka import make_async_container

from catalogs.brands.configuration import BrandsProvider
from catalogs.brands.contracts import BrandChecker
from catalogs.brands.services.brand_checker import SqlAlchemyBrandChecker
from catalogs.categories.configuration import CategoriesProvider
from catalogs.categories.contracts import CategoryChecker
from catalogs.categories.services.category_checker import SqlAlchemyCategoryChecker
from catalogs.di import CatalogsProvider
from catalogs.products.configuration import ProductsProvider
from catalogs.products.features.creating_product.v1.create_product import CreateProductHandler
from catalogs.suppliers.configuration import SuppliersProvider
from catalogs.suppliers.contracts import SupplierChecker
from catalogs.suppliers.services.supplier_checker import SqlAlchemySupplierChecker
from platform_abstractions.commands import CommandBus
from platform_abstractions.events import DomainEventPublisher
from platform_abstractions.persistence import UnitOfWork
from platform_abstractions.queries import QueryBus
from platform_core.di import CoreProvider
from platform_messaging import MessagingProvider
from platform_persistence_postgres import PostgresProvider


async def should_resolve_transactional_services_when_platform_providers_are_composed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_CONNECTION_STRING", "postgresql+asyncpg://localhost/catalogs")
    monkeypatch.setenv("RABBITMQ_HOST", "localhost")
    container = make_async_container(
        CoreProvider(),
        PostgresProvider(),
        MessagingProvider(),
        CatalogsProvider(),
        BrandsProvider(),
        CategoriesProvider(),
        SuppliersProvider(),
        ProductsProvider(),
    )
    try:
        async with container() as scope:
            assert await scope.get(CommandBus) is not None
            assert await scope.get(QueryBus) is not None
            assert await scope.get(DomainEventPublisher) is not None
            assert await scope.get(UnitOfWork) is not None
            assert await scope.get(CreateProductHandler) is not None
            assert isinstance(await scope.get(BrandChecker), SqlAlchemyBrandChecker)
            assert isinstance(await scope.get(CategoryChecker), SqlAlchemyCategoryChecker)
            assert isinstance(await scope.get(SupplierChecker), SqlAlchemySupplierChecker)
            brand_checker = await scope.get(BrandChecker)
            category_checker = await scope.get(CategoryChecker)
            supplier_checker = await scope.get(SupplierChecker)
            assert await scope.get(BrandChecker) is brand_checker
            assert await scope.get(CategoryChecker) is category_checker
            assert await scope.get(SupplierChecker) is supplier_checker
        async with container() as scope:
            assert await scope.get(BrandChecker) is not brand_checker
            assert await scope.get(CategoryChecker) is not category_checker
            assert await scope.get(SupplierChecker) is not supplier_checker
    finally:
        await container.close()
