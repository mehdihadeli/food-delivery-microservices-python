from collections.abc import Awaitable, Callable
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.dtos.v1.product_dto import ProductDto
from catalogs.products.exceptions import ProductNotFoundException
from catalogs.products.features.getting_product_by_id.v1.get_product_by_id import (
    GetProductById,
    GetProductByIdHandler,
)
from catalogs.products.models import Product
from catalogs.shared.exceptions import InvalidValueException


async def should_return_product_when_identifier_exists(
    make_product: Callable[..., Awaitable[Product]],
) -> None:
    product = await make_product()
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = product

    result = await GetProductByIdHandler(session).handle(GetProductById(id=product.id))

    assert result == ProductDto.model_validate(product)
    session.get.assert_awaited_once_with(Product, product.id)


async def should_raise_not_found_when_product_does_not_exist() -> None:
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = None

    with pytest.raises(ProductNotFoundException):
        await GetProductByIdHandler(session).handle(GetProductById(id=1))


def should_reject_identifier_when_it_is_not_positive() -> None:
    with pytest.raises(InvalidValueException):
        GetProductById(id=0)


def should_key_cache_by_product_id_when_querying_by_id() -> None:
    query = GetProductById(id=7)

    assert query.cache_key == "products:7"
    assert query.tags == frozenset({"products"})
