from http import HTTPStatus
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from catalogs.products.models import ProductView
from platform_testing.shared_fixture import SharedFixture

PRODUCTS_URL = "/api/v1/products"


def _payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Green tea",
        "price": "9.50",
        "available_stock": 5,
        "restock_threshold": 3,
        "max_stock_threshold": 20,
        "size": "M",
        "color": "blue",
        "product_type": "food",
        "width": 1,
        "height": 2,
        "depth": 3,
        "category_id": 1,
        "supplier_id": 1,
        "brand_id": 1,
        "images": [{"url": "https://example.com/image.jpg", "is_main": True}],
    }
    return payload | overrides


async def should_reject_creation_when_client_is_unauthenticated(
    guest_client: httpx.AsyncClient,
) -> None:
    response = await guest_client.post(PRODUCTS_URL, json=_payload())

    assert response.status_code == HTTPStatus.UNAUTHORIZED


async def should_return_created_with_location_when_request_is_valid(
    integration_test: SharedFixture, admin_client: httpx.AsyncClient
) -> None:
    response = await admin_client.post(PRODUCTS_URL, json=_payload())

    assert response.status_code == HTTPStatus.CREATED
    product_id = response.json()["id"]
    assert response.headers["Location"].endswith(f"{PRODUCTS_URL}/{product_id}")
    factory = await integration_test.factory.container.get(async_sessionmaker[AsyncSession])
    async with factory() as session:
        assert await session.get(ProductView, product_id) is not None


async def should_return_bad_request_when_price_is_not_positive(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.post(PRODUCTS_URL, json=_payload(price="0"))

    assert response.status_code == HTTPStatus.BAD_REQUEST


async def should_return_unprocessable_entity_when_restock_threshold_exceeds_maximum(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.post(
        PRODUCTS_URL, json=_payload(restock_threshold=30, max_stock_threshold=20)
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def should_return_bad_request_when_two_images_are_main(
    admin_client: httpx.AsyncClient,
) -> None:
    images = [
        {"url": "https://example.com/a.jpg", "is_main": True},
        {"url": "https://example.com/b.jpg", "is_main": True},
    ]

    response = await admin_client.post(PRODUCTS_URL, json=_payload(images=images))

    assert response.status_code == HTTPStatus.BAD_REQUEST


async def should_return_not_found_when_category_does_not_exist(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.post(PRODUCTS_URL, json=_payload(category_id=999_999))

    assert response.status_code == HTTPStatus.NOT_FOUND
