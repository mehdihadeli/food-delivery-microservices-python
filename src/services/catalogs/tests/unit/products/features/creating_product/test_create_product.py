from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.brands.exceptions import BrandNotFoundException
from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.models import Category
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.features.creating_product.v1.create_product import (
    CreateProduct,
    CreateProductHandler,
    CreateProductImage,
)
from catalogs.products.models import Product, ProductColor, ProductType
from catalogs.products.models.value_objects import (
    Dimensions,
    ImageUrl,
    Price,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.suppliers.models.value_objects import SupplierId
from catalogs_testkit.checkers import InMemoryReferenceChecker
from platform_core.ids import SnowflakeIdGenerator


def _session() -> MagicMock:
    session = MagicMock(spec=AsyncSession)
    session.get = AsyncMock(return_value=Category(id=12, name="Beverages"))
    return session


def _command() -> CreateProduct:
    return CreateProduct(
        name=ProductName("Green tea"),
        price=Price(Decimal("9.50")),
        stock=Stock(available=0, restock_threshold=3, max_threshold=20),
        size=ProductSize("M"),
        color=ProductColor.BLUE,
        product_type=ProductType.FOOD,
        dimensions=Dimensions(width=1, height=2, depth=3),
        category_id=CategoryId(12),
        supplier_id=SupplierId(13),
        brand_id=BrandId(11),
        images=(CreateProductImage(url=ImageUrl("https://example.com/image.jpg"), is_main=True),),
    )


async def should_stage_product_and_images_when_references_exist(
    checker: InMemoryReferenceChecker,
) -> None:
    session = _session()
    handler = CreateProductHandler(session, SnowflakeIdGenerator(), checker, checker, checker)

    product_id = await handler.handle(_command())

    product = session.add.call_args.args[0]
    assert isinstance(product, Product)
    assert product.id == product_id
    assert product.available_stock == 0
    assert len(product.images) == 1
    assert product.images[0].id > 0


async def should_not_stage_product_when_brand_does_not_exist() -> None:
    checker = InMemoryReferenceChecker(category_ids={12}, supplier_ids={13})
    session = _session()
    handler = CreateProductHandler(session, SnowflakeIdGenerator(), checker, checker, checker)

    with pytest.raises(BrandNotFoundException):
        await handler.handle(_command())

    session.add.assert_not_called()
