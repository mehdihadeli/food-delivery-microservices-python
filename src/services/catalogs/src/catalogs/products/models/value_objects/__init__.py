"""Product value objects."""

from catalogs.products.models.value_objects.dimensions import Dimensions
from catalogs.products.models.value_objects.image_url import ImageUrl
from catalogs.products.models.value_objects.price import MAX_PRICE, Price
from catalogs.products.models.value_objects.product_description import ProductDescription
from catalogs.products.models.value_objects.product_id import ProductId
from catalogs.products.models.value_objects.product_information import ProductInformation
from catalogs.products.models.value_objects.product_name import ProductName
from catalogs.products.models.value_objects.product_size import ProductSize
from catalogs.products.models.value_objects.stock import Stock

__all__ = [
    "MAX_PRICE",
    "Dimensions",
    "ImageUrl",
    "Price",
    "ProductDescription",
    "ProductId",
    "ProductInformation",
    "ProductName",
    "ProductSize",
    "Stock",
]
