"""Query and handler for retrieving a product. Responses are cached by product id."""

from dataclasses import dataclass

from mediatr import Mediator
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.caching import PRODUCT_CACHE_TAG, product_cache_key
from catalogs.products.dtos.v1.product_dto import ProductDto
from catalogs.products.exceptions import ProductNotFoundException
from catalogs.products.models import Product
from catalogs.products.models.value_objects import ProductId
from platform_abstractions.caching import CacheRequest
from platform_abstractions.queries import Query


@dataclass(frozen=True, slots=True)
class GetProductById(Query[ProductDto], CacheRequest):
    id: int

    def __post_init__(self) -> None:
        ProductId(self.id)

    @property
    def cache_key(self) -> str:
        return product_cache_key(self.id)

    @property
    def tags(self) -> frozenset[str]:
        return frozenset({PRODUCT_CACHE_TAG})


@Mediator.handler
class GetProductByIdHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, request: GetProductById) -> ProductDto:
        # Cache the DTO rather than the ORM entity: cached values must be detached plain data.
        product = await self._session.get(Product, request.id)
        if product is None:
            raise ProductNotFoundException(request.id)
        return ProductDto.model_validate(product)
