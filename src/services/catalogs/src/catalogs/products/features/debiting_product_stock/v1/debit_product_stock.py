"""Command and handler for removing stock from a product."""

from dataclasses import dataclass

from mediatr import Mediator
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.caching import product_cache_key
from catalogs.products.exceptions import ProductNotFoundException
from catalogs.products.models import Product
from catalogs.products.models.value_objects import ProductId
from platform_abstractions.caching import InvalidateCacheRequest
from platform_abstractions.commands import Command, TxRequest


@dataclass(frozen=True, slots=True, kw_only=True)
class DebitProductStock(Command[int], TxRequest, InvalidateCacheRequest):
    product_id: ProductId
    quantity: int

    @property
    def cache_keys(self) -> list[str]:
        return [product_cache_key(self.product_id.value)]


@Mediator.handler
class DebitProductStockHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, request: DebitProductStock) -> int:
        product = await self._session.get(Product, request.product_id.value)
        if product is None:
            raise ProductNotFoundException(request.product_id.value)
        return product.debit_stock(request.quantity)
