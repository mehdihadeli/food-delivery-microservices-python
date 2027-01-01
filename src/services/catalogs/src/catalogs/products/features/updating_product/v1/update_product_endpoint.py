"""Endpoint that updates a product by id."""

from decimal import Decimal
from http import HTTPStatus
from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Body, Path, Response
from pydantic import BaseModel, Field

from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.features.updating_product.v1.update_product import UpdateProduct
from catalogs.products.models import ProductColor, ProductStatus, ProductType
from catalogs.products.models.value_objects import (
    Dimensions,
    Price,
    ProductDescription,
    ProductId,
    ProductName,
    ProductSize,
)
from catalogs.shared.extensions.host_application_builder.authorization import CATALOGS_WRITE
from catalogs.suppliers.models.value_objects import SupplierId
from platform_core.mediator import ScopedMediator
from platform_persistence_postgres.base import PRICE_PRECISION, PRICE_SCALE, ColumnLength
from platform_web import MinimalEndpoint, problem_responses


class UpdateProductRequest(BaseModel):
    name: str = Field(min_length=1, max_length=ColumnLength.MEDIUM, description="Product name.")
    description: str | None = Field(default=None, description="Optional product description.")
    price: Decimal = Field(
        gt=0,
        max_digits=PRICE_PRECISION,
        decimal_places=PRICE_SCALE,
        description="Unit price; must be positive.",
    )
    restock_threshold: int = Field(ge=1, description="Stock level that triggers a restock.")
    max_stock_threshold: int = Field(ge=1, description="Largest stock level allowed.")
    size: str = Field(min_length=1, max_length=ColumnLength.NORMAL, description="Product size.")
    color: ProductColor = Field(description="Product color.")
    product_type: ProductType = Field(description="Product type.")
    status: ProductStatus = Field(description="Product availability status.")
    width: int = Field(ge=1, description="Width.")
    height: int = Field(ge=1, description="Height.")
    depth: int = Field(ge=1, description="Depth.")
    category_id: int = Field(ge=1, description="Id of the product's category.")
    supplier_id: int = Field(ge=1, description="Id of the product's supplier.")
    brand_id: int = Field(ge=1, description="Id of the product's brand.")


def to_command(product_id: int, request: UpdateProductRequest) -> UpdateProduct:
    return UpdateProduct(
        product_id=ProductId(product_id),
        name=ProductName(request.name),
        description=ProductDescription(request.description) if request.description else None,
        price=Price(request.price),
        restock_threshold=request.restock_threshold,
        max_stock_threshold=request.max_stock_threshold,
        size=ProductSize(request.size),
        color=request.color,
        product_type=request.product_type,
        status=request.status,
        dimensions=Dimensions(width=request.width, height=request.height, depth=request.depth),
        category_id=CategoryId(request.category_id),
        supplier_id=SupplierId(request.supplier_id),
        brand_id=BrandId(request.brand_id),
    )


class UpdateProductEndpoint(MinimalEndpoint):
    group_name = "Products"

    def map_endpoint(self, router: APIRouter) -> None:
        @router.post(
            "/products/{product_id}",
            dependencies=[CATALOGS_WRITE],
            status_code=HTTPStatus.NO_CONTENT,
            response_class=Response,
            summary="Update product",
            responses=problem_responses(
                {
                    400: "The request is malformed or fails validation.",
                    404: "The product, category, supplier or brand does not exist.",
                    422: "A domain rule rejects the request.",
                }
            ),
        )
        async def update_product(
            product_id: Annotated[int, Path(ge=1, description="Product id.")],
            request: Annotated[UpdateProductRequest, Body()],
            mediator: FromDishka[ScopedMediator],
        ) -> Response:
            await mediator.send(to_command(product_id, request))
            return Response(status_code=HTTPStatus.NO_CONTENT)
