from typing import Annotated

from dishka.integrations.fastapi import FromDishka
from fastapi import APIRouter, Path
from pydantic import BaseModel, Field

from catalogs.products.dtos.v1.product_dto import ProductDto
from catalogs.products.features.getting_product_by_id.v1.get_product_by_id import GetProductById
from catalogs.shared.extensions.host_application_builder.authorization import CATALOGS_READ
from platform_core.mediator import ScopedMediator
from platform_web import MinimalEndpoint, problem_responses


class GetProductByIdResponse(BaseModel):
    product: ProductDto = Field(description="The requested product.")


class GetProductByIdEndpoint(MinimalEndpoint):
    group_name = "Products"

    def map_endpoint(self, router: APIRouter) -> None:
        @router.get(
            "/products/{product_id}",
            dependencies=[CATALOGS_READ],
            summary="Get product by id",
            responses=problem_responses(
                {404: "The product does not exist.", 400: "The id is not valid."}
            ),
        )
        async def get_product_by_id(
            product_id: Annotated[int, Path(ge=1, description="Product id.")],
            mediator: FromDishka[ScopedMediator],
        ) -> GetProductByIdResponse:
            product = await mediator.send(GetProductById(id=product_id))
            return GetProductByIdResponse(product=product)
