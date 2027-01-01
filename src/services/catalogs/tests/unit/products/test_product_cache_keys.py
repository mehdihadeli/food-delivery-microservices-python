from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.features.debiting_product_stock.v1.debit_product_stock import (
    DebitProductStock,
)
from catalogs.products.features.replenishing_product_stock.v1.replenish_product_stock import (
    ReplenishProductStock,
)
from catalogs.products.features.updating_product.v1.update_product import UpdateProduct
from catalogs.products.models import ProductColor, ProductStatus, ProductType
from catalogs.products.models.value_objects import (
    Dimensions,
    Price,
    ProductId,
    ProductName,
    ProductSize,
)
from catalogs.suppliers.models.value_objects import SupplierId


def should_invalidate_product_key_when_debiting_stock() -> None:
    command = DebitProductStock(product_id=ProductId(7), quantity=1)

    assert command.cache_keys == ["products:7"]


def should_invalidate_product_key_when_replenishing_stock() -> None:
    command = ReplenishProductStock(product_id=ProductId(7), quantity=1)

    assert command.cache_keys == ["products:7"]


def should_invalidate_product_key_when_updating_product() -> None:
    command = UpdateProduct(
        product_id=ProductId(7),
        name=ProductName("Green tea"),
        price=Price.of("9.50"),
        restock_threshold=3,
        max_stock_threshold=20,
        size=ProductSize("M"),
        color=ProductColor.BLUE,
        product_type=ProductType.FOOD,
        status=ProductStatus.AVAILABLE,
        dimensions=Dimensions(width=1, height=2, depth=3),
        category_id=CategoryId(12),
        supplier_id=SupplierId(13),
        brand_id=BrandId(11),
    )

    assert command.cache_keys == ["products:7"]
