from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from catalogs.brands.contracts import BrandChecker
from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.contracts import CategoryChecker
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.features.creating_product.v1.create_product import (
    CreateProduct,
    CreateProductImage,
)
from catalogs.products.features.getting_product_by_id.v1.get_product_by_id import GetProductById
from catalogs.products.models import ProductColor, ProductType, ProductView
from catalogs.products.models.value_objects import (
    Dimensions,
    ImageUrl,
    Price,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.suppliers.contracts import SupplierChecker
from catalogs.suppliers.models.value_objects import SupplierId
from platform_testing.shared_fixture import SharedFixture


async def should_commit_product_and_view_when_command_succeeds(
    integration_test: SharedFixture,
) -> None:
    factory = await integration_test.factory.container.get(async_sessionmaker[AsyncSession])

    async with integration_test.factory.container() as scope:
        brand_checker = await scope.get(BrandChecker)
        category_checker = await scope.get(CategoryChecker)
        supplier_checker = await scope.get(SupplierChecker)
        assert await brand_checker.brand_exists(BrandId(1))
        assert not await brand_checker.brand_exists(BrandId(999999))
        assert await category_checker.category_exists(CategoryId(1))
        assert not await category_checker.category_exists(CategoryId(999999))
        assert await supplier_checker.supplier_exists(SupplierId(1))
        assert not await supplier_checker.supplier_exists(SupplierId(999999))

    product_id = await integration_test.factory.send_command(
        CreateProduct(
            name=ProductName("Green tea"),
            price=Price(Decimal("9.50")),
            stock=Stock(available=0, restock_threshold=3, max_threshold=20),
            size=ProductSize("M"),
            color=ProductColor.BLUE,
            product_type=ProductType.FOOD,
            dimensions=Dimensions(width=1, height=2, depth=3),
            category_id=CategoryId(1),
            supplier_id=SupplierId(1),
            brand_id=BrandId(1),
            images=(CreateProductImage(url=ImageUrl("https://example.com/image.jpg")),),
        )
    )

    product = await integration_test.factory.send_query(GetProductById(id=product_id))
    assert product.name == "Green tea"
    assert len(product.images) == 1
    async with factory() as session:
        view = await session.get(ProductView, product_id)
        assert view is not None
        assert view.product_name == product.name
