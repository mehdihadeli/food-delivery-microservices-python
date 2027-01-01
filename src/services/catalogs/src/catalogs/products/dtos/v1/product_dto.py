from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from catalogs.products.dtos.v1.product_image_dto import ProductImageDto
from catalogs.products.models import ProductColor, ProductStatus, ProductType


class ProductDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Product id.")
    name: str = Field(description="Product name.")
    description: str | None = Field(description="Optional product description.")
    product_type: ProductType = Field(description="Kind of product.")
    status: ProductStatus = Field(description="Availability status.")
    color: ProductColor = Field(description="Product color.")
    size: str = Field(description="Product size.")
    price: Decimal = Field(description="Unit price.")
    info_title: str = Field(description="Title of the product information.")
    info_content: str = Field(description="Content of the product information.")
    width: int = Field(description="Width.")
    height: int = Field(description="Height.")
    depth: int = Field(description="Depth.")
    available_stock: int = Field(description="Units currently in stock.")
    restock_threshold: int = Field(description="Stock level that triggers a restock.")
    max_stock_threshold: int = Field(description="Largest stock level allowed.")
    category_id: int = Field(description="Category id.")
    supplier_id: int = Field(description="Supplier id.")
    brand_id: int = Field(description="Brand id.")
    images: list[ProductImageDto] = Field(description="Images of the product.")
