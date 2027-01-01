"""Product aggregate, its entities, enums, value objects and read row."""

from catalogs.products.models.product import Product
from catalogs.products.models.product_color import ProductColor
from catalogs.products.models.product_image import ProductImage
from catalogs.products.models.product_status import ProductStatus
from catalogs.products.models.product_type import ProductType
from catalogs.products.models.product_view import ProductView

__all__ = [
    "Product",
    "ProductColor",
    "ProductImage",
    "ProductStatus",
    "ProductType",
    "ProductView",
]
