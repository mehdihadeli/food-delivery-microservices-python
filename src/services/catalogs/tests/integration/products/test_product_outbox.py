from decimal import Decimal

import pytest

from catalogs.brands.exceptions.application.brand_not_found_exception import (
    BrandNotFoundException,
)
from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.features.creating_product.v1.create_product import CreateProduct
from catalogs.products.models import ProductColor, ProductType
from catalogs.products.models.value_objects import (
    Dimensions,
    Price,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.suppliers.models.value_objects import SupplierId
from food_delivery_contracts.catalogs.events import ProductCreatedV1
from platform_testing.shared_fixture import SharedFixture


def _create_product(*, brand_id: int = 1) -> CreateProduct:
    return CreateProduct(
        name=ProductName("Green tea"),
        price=Price(Decimal("9.50")),
        stock=Stock(available=5, restock_threshold=3, max_threshold=20),
        size=ProductSize("M"),
        color=ProductColor.BLUE,
        product_type=ProductType.FOOD,
        dimensions=Dimensions(width=1, height=2, depth=3),
        category_id=CategoryId(1),
        supplier_id=SupplierId(1),
        brand_id=BrandId(brand_id),
        images=(),
    )


async def should_publish_product_created_when_command_commits(
    integration_test: SharedFixture,
) -> None:
    async with integration_test.spy_on(ProductCreatedV1) as spy:
        product_id = await integration_test.factory.send_command(_create_product())

        await spy.should_receive(
            ProductCreatedV1,
            lambda payload: payload["id"] == product_id and payload["category_id"] == 1,
        )


async def should_not_publish_product_created_when_command_fails(
    integration_test: SharedFixture,
) -> None:
    async with integration_test.spy_on(ProductCreatedV1) as spy:
        with pytest.raises(BrandNotFoundException):
            await integration_test.factory.send_command(_create_product(brand_id=999_999))

        await spy.should_not_receive(ProductCreatedV1)
