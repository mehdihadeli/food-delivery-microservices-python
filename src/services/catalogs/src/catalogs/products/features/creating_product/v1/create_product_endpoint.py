from decimal import Decimal

from dishka.integrations.fastapi import DishkaRoute
from fastapi import APIRouter
from pydantic import BaseModel, Field

from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.features.creating_product.v1.create_product import (
    CreateProduct,
    CreateProductImage,
)
from catalogs.products.models import ProductColor, ProductStatus, ProductType
from catalogs.products.models.value_objects import (
    Dimensions,
    ImageUrl,
    Price,
    ProductDescription,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.shared.extensions.host_application_builder.authorization import CATALOGS_WRITE
from catalogs.suppliers.models.value_objects import SupplierId
from platform_persistence_postgres.base import PRICE_PRECISION, PRICE_SCALE, ColumnLength
from platform_web import MinimalEndpoint, map_command_endpoint_with_result, problem_responses


class CreateProductImageRequest(BaseModel):
    url: str = Field(min_length=1, max_length=ColumnLength.EXTRA_LONG, description="Image URL.")
    is_main: bool = Field(default=False, description="Whether this is the main image.")


class CreateProductRequest(BaseModel):
    name: str = Field(min_length=1, max_length=ColumnLength.MEDIUM, description="Product name.")
    description: str | None = Field(default=None, description="Optional product description.")
    price: Decimal = Field(
        gt=0,
        max_digits=PRICE_PRECISION,
        decimal_places=PRICE_SCALE,
        description="Unit price greater than zero, with at most two decimal places.",
    )
    available_stock: int = Field(ge=0, description="Units in stock at creation.")
    restock_threshold: int = Field(ge=1, description="Stock level that triggers a restock.")
    max_stock_threshold: int = Field(ge=1, description="Largest stock level allowed.")
    size: str = Field(min_length=1, max_length=ColumnLength.NORMAL, description="Product size.")
    color: ProductColor = Field(description="Product color.")
    product_type: ProductType = Field(description="Kind of product.")
    status: ProductStatus = Field(default=ProductStatus.AVAILABLE, description="Availability.")
    width: int = Field(ge=1, description="Width.")
    height: int = Field(ge=1, description="Height.")
    depth: int = Field(ge=1, description="Depth.")
    category_id: int = Field(ge=1, description="Id of an existing category.")
    supplier_id: int = Field(ge=1, description="Id of an existing supplier.")
    brand_id: int = Field(ge=1, description="Id of an existing brand.")
    images: list[CreateProductImageRequest] = Field(
        default_factory=list, description="Images of the product."
    )


class CreateProductResponse(BaseModel):
    id: int = Field(description="Id of the created product.")


def to_command(request: CreateProductRequest) -> CreateProduct:
    return CreateProduct(
        name=ProductName(request.name),
        description=ProductDescription(request.description) if request.description else None,
        price=Price(request.price),
        stock=Stock(
            available=request.available_stock,
            restock_threshold=request.restock_threshold,
            max_threshold=request.max_stock_threshold,
        ),
        size=ProductSize(request.size),
        color=request.color,
        product_type=request.product_type,
        status=request.status,
        dimensions=Dimensions(width=request.width, height=request.height, depth=request.depth),
        category_id=CategoryId(request.category_id),
        supplier_id=SupplierId(request.supplier_id),
        brand_id=BrandId(request.brand_id),
        images=tuple(
            CreateProductImage(url=ImageUrl(image.url), is_main=image.is_main)
            for image in request.images
        ),
    )


class CreateProductEndpoint(MinimalEndpoint):
    group_name = "Products"

    def map_endpoint(self, router: APIRouter) -> None:
        # Sub-router carries the write guard; the command helper has no dependencies parameter.
        # DishkaRoute must match the parent router so FromDishka parameters
        # resolve, not become fields.
        secured = APIRouter(dependencies=[CATALOGS_WRITE], route_class=DishkaRoute)
        map_command_endpoint_with_result(
            secured,
            "/products",
            request_model=CreateProductRequest,
            to_command=to_command,
            response_model=CreateProductResponse,
            to_response=lambda product_id: CreateProductResponse(id=product_id),
            status_code=201,
            get_id=lambda product_id: product_id,
            summary="Create product",
            responses=problem_responses(
                {
                    400: "The request is malformed or fails validation.",
                    404: "The category, supplier or brand does not exist.",
                    422: "A domain rule rejects the request.",
                }
            ),
        )
        router.include_router(secured)
