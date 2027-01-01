from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Path
from pydantic import BaseModel, Field

from catalogs.products.dtos.v1.product_view_dto import ProductViewDto
from catalogs.products.features.getting_products_view.v1.get_products_view import GetProductsView
from catalogs.shared.extensions.host_application_builder.authorization import CATALOGS_READ
from platform_core.mediator import ScopedMediator
from platform_web import MinimalEndpoint, problem_responses


class GetProductsViewResponse(BaseModel):
    """One page of product view rows with paging metadata."""

    items: list[ProductViewDto] = Field(description="Product view rows on the requested page.")
    total_items: int = Field(description="Number of product view rows across all pages.")
    page: int = Field(description="The page that was returned.")
    page_size: int = Field(description="The page size that was applied.")


class GetProductsViewEndpoint(MinimalEndpoint):
    group_name = "Products"

    def map_endpoint(self, router: APIRouter) -> None:
        @router.get(
            "/products/products-view/{page}/{pageSize}",
            dependencies=[CATALOGS_READ],
            summary="Get the products view",
            responses=problem_responses(
                {422: "The page or page size is below the allowed bounds."}
            ),
        )
        async def get_products_view(
            page: Annotated[int, Path(description="One-based page to return.")],
            page_size: Annotated[int, Path(alias="pageSize", description="Rows per page.")],
            mediator: FromDishka[ScopedMediator],
        ) -> GetProductsViewResponse:
            result = await mediator.send(GetProductsView(page=page, page_size=page_size))
            return GetProductsViewResponse(
                items=[ProductViewDto.model_validate(row) for row in result.items],
                total_items=result.total_items,
                page=result.page,
                page_size=result.page_size,
            )
