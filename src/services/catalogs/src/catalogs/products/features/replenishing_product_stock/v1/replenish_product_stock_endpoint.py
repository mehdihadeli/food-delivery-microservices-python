"""Endpoint that adds stock to a product."""

from http import HTTPStatus
from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Body, Path, Response
from pydantic import BaseModel, Field

from catalogs.products.features.replenishing_product_stock.v1.replenish_product_stock import (
    ReplenishProductStock,
)
from catalogs.products.models.value_objects import ProductId
from catalogs.shared.extensions.host_application_builder.authorization import CATALOGS_WRITE
from platform_core.mediator import ScopedMediator
from platform_web import MinimalEndpoint, problem_responses


class ReplenishProductStockRequest(BaseModel):
    quantity: int = Field(gt=0, description="Number of units to add; must be positive.")


class ReplenishProductStockEndpoint(MinimalEndpoint):
    group_name = "Products"

    def map_endpoint(self, router: APIRouter) -> None:
        @router.post(
            "/products/{product_id}/replenish-stock",
            dependencies=[CATALOGS_WRITE],
            status_code=HTTPStatus.NO_CONTENT,
            response_class=Response,
            summary="Replenish product stock",
            responses=problem_responses(
                {
                    400: "The request is malformed or the quantity is not positive.",
                    404: "The product does not exist.",
                    409: "The new stock level would exceed the maximum threshold.",
                }
            ),
        )
        async def replenish_product_stock(
            product_id: Annotated[int, Path(ge=1, description="Product id.")],
            request: Annotated[ReplenishProductStockRequest, Body()],
            mediator: FromDishka[ScopedMediator],
        ) -> Response:
            await mediator.send(
                ReplenishProductStock(product_id=ProductId(product_id), quantity=request.quantity)
            )
            return Response(status_code=HTTPStatus.NO_CONTENT)
