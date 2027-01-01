"""Fixtures for Catalogs unit tests: in-memory checkers and a product factory."""

from collections.abc import Awaitable, Callable
from decimal import Decimal

import pytest

from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.models import (
    Product,
    ProductColor,
    ProductImage,
    ProductStatus,
    ProductType,
)
from catalogs.products.models.value_objects import (
    Dimensions,
    Price,
    ProductId,
    ProductInformation,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.suppliers.models.value_objects import SupplierId
from catalogs_testkit.checkers import InMemoryReferenceChecker

ProductFactory = Callable[..., Awaitable[Product]]

BRAND_ID = 11
CATEGORY_ID = 12
SUPPLIER_ID = 13


@pytest.fixture
def checker() -> InMemoryReferenceChecker:
    return InMemoryReferenceChecker(
        brand_ids={BRAND_ID, 21},
        category_ids={CATEGORY_ID, 22},
        supplier_ids={SUPPLIER_ID, 23},
    )


@pytest.fixture
def make_product(checker: InMemoryReferenceChecker) -> ProductFactory:
    """Creates a valid product; override stock or images per test, events are cleared."""

    async def factory(
        *,
        stock: Stock | None = None,
        images: list[ProductImage] | None = None,
        clear_events: bool = True,
    ) -> Product:
        product = await Product.create(
            product_id=ProductId(1),
            name=ProductName("Green tea"),
            price=Price(Decimal("9.50")),
            stock=stock or Stock(available=10, restock_threshold=3, max_threshold=20),
            status=ProductStatus.AVAILABLE,
            product_type=ProductType.FOOD,
            color=ProductColor.BLUE,
            size=ProductSize("M"),
            dimensions=Dimensions(width=1, height=2, depth=3),
            information=ProductInformation(title="Tea", content="Loose leaf"),
            category_id=CategoryId(CATEGORY_ID),
            category_name="Beverages",
            supplier_id=SupplierId(SUPPLIER_ID),
            brand_id=BrandId(BRAND_ID),
            supplier_checker=checker,
            brand_checker=checker,
            category_checker=checker,
            images=images or [],
        )
        if clear_events:
            product.clear_domain_events()
        return product

    return factory
