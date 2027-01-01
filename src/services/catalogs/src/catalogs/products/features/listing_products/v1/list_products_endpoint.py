from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from catalogs.products.dtos.v1.product_dto import ProductDto
from catalogs.products.features.listing_products.v1.list_products import ListProducts
from catalogs.shared.extensions.host_application_builder.authorization import CATALOGS_READ
from platform_core.mediator import ScopedMediator
from platform_web import MinimalEndpoint, problem_responses


class ListProductsRequest(BaseModel):
    """Query string accepted by the product list endpoint."""

    page_number: int = Field(
        default=1,
        alias="pageNumber",
        description="One-based page to return; must be at least 1.",
    )
    page_size: int = Field(
        default=10,
        alias="pageSize",
        description="Number of products per page, between 1 and 100.",
    )
    filters: str | None = Field(
        default=None,
        description=(
            "Filter expression, for example name@=phone. "
            "Allowed fields: id, name, category_id, price."
        ),
    )
    sort_order: str | None = Field(
        default=None,
        alias="sortOrder",
        description=(
            "Sort expression, for example -name. Allowed fields: id, name, category_id. "
            "Defaults to newest first."
        ),
    )


class ListProductsResponse(BaseModel):
    """One page of products with paging metadata."""

    items: list[ProductDto] = Field(description="Products on the requested page.")
    total_items: int = Field(
        description="Number of products matching the filters across all pages."
    )
    page_number: int = Field(description="The page that was returned.")
    page_size: int = Field(description="The page size that was applied.")


class ListProductsEndpoint(MinimalEndpoint):
    group_name = "Products"

    def map_endpoint(self, router: APIRouter) -> None:
        @router.get(
            "/products",
            dependencies=[CATALOGS_READ],
            summary="List products",
            responses=problem_responses(
                {422: "A filter or sort field is unknown, or a paging value is out of bounds."}
            ),
        )
        async def list_products(
            params: Annotated[ListProductsRequest, Query()],
            mediator: FromDishka[ScopedMediator],
        ) -> ListProductsResponse:
            page = await mediator.send(
                ListProducts(
                    page_number=params.page_number,
                    page_size=params.page_size,
                    filters=params.filters,
                    sort_order=params.sort_order,
                )
            )
            return ListProductsResponse(
                items=[ProductDto.model_validate(product) for product in page.items],
                total_items=page.total_items,
                page_number=page.page,
                page_size=page.page_size,
            )
