from collections.abc import Awaitable, Callable, Iterable
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.dtos.v1.product_dto import ProductDto
from catalogs.products.exceptions import ProductNotFoundException
from catalogs.products.features.debiting_product_stock.v1.debit_product_stock import (
    DebitProductStock,
)
from catalogs.products.features.getting_product_by_id.v1.get_product_by_id import (
    GetProductById,
    GetProductByIdHandler,
)
from catalogs.products.models import Product
from catalogs.products.models.value_objects import ProductId
from platform_abstractions.caching import CacheEntryOptions
from platform_caching import CachingBehavior, InvalidateCachingBehavior


class InMemoryCache:
    def __init__(self) -> None:
        self.items: dict[str, object] = {}

    async def get[T](self, key: str, value_type: type[T]) -> T | None:
        value = self.items.get(key)
        return value if isinstance(value, value_type) else None

    async def get_or_create[T](
        self,
        key: str,
        factory: Callable[[], Awaitable[T]],
        value_type: type[T],
        options: CacheEntryOptions | None = None,
    ) -> T:
        value = await factory()
        self.items[key] = value
        return value

    async def set(self, key: str, value: object, options: CacheEntryOptions | None = None) -> None:
        self.items[key] = value

    async def exists(self, key: str) -> bool:
        return key in self.items

    async def remove(self, key: str) -> None:
        self.items.pop(key, None)

    async def remove_by_tags(self, tags: Iterable[str]) -> None:
        return None


async def _query_product(
    cache: InMemoryCache, handler: GetProductByIdHandler, query: GetProductById
) -> ProductDto:
    async def call_next() -> ProductDto:
        return await handler.handle(query)

    return await CachingBehavior(cache).handle(query, call_next)


async def should_serve_product_from_cache_when_queried_again(
    make_product: Callable[..., Awaitable[Product]],
) -> None:
    product = await make_product()
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = product
    cache = InMemoryCache()
    handler = GetProductByIdHandler(session)
    query = GetProductById(id=product.id)

    first = await _query_product(cache, handler, query)
    second = await _query_product(cache, handler, query)

    assert first == second == ProductDto.model_validate(product)
    session.get.assert_awaited_once_with(Product, product.id)


async def should_not_cache_product_when_it_does_not_exist() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = None
    cache = InMemoryCache()
    handler = GetProductByIdHandler(session)
    query = GetProductById(id=3)

    with pytest.raises(ProductNotFoundException):
        await _query_product(cache, handler, query)
    with pytest.raises(ProductNotFoundException):
        await _query_product(cache, handler, query)

    assert cache.items == {}
    assert session.get.await_count == 2


async def should_evict_product_key_when_stock_is_debited(
    make_product: Callable[..., Awaitable[Product]],
) -> None:
    product = await make_product()
    cache = InMemoryCache()
    cache.items["products:1"] = ProductDto.model_validate(product)
    command = DebitProductStock(product_id=ProductId(1), quantity=1)

    async def call_next() -> None:
        return None

    await InvalidateCachingBehavior(cache).handle(command, call_next)

    assert "products:1" not in cache.items
