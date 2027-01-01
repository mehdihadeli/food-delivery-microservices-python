from http import HTTPStatus
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.models import Product
from platform_testing.shared_fixture import SharedFixture

PRODUCTS_URL = "/api/v1/products"


def _create_payload() -> dict[str, Any]:
    return {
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


def _update_payload(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "description": "Updated description",
        "price": "5.00",
        "restock_threshold": 3,
        "max_stock_threshold": 20,
        "size": "M",
        "color": "blue",
        "product_type": "food",
        "status": "available",
        "width": 1,
        "height": 2,
        "depth": 3,
        "category_id": 1,
        "supplier_id": 1,
        "brand_id": 1,
    }


async def _create_product(admin_client: httpx.AsyncClient) -> int:
    response = await admin_client.post(PRODUCTS_URL, json=_create_payload())
    assert response.status_code == HTTPStatus.CREATED
    product_id: int = response.json()["id"]
    return product_id


async def _get_product(admin_client: httpx.AsyncClient, product_id: int) -> dict[str, Any]:
    response = await admin_client.get(f"{PRODUCTS_URL}/{product_id}")
    assert response.status_code == HTTPStatus.OK
    body: dict[str, Any] = response.json()["product"]
    return body


async def should_serve_cached_product_when_database_changes_outside_the_application(
    admin_client: httpx.AsyncClient,
    integration_test: SharedFixture,
) -> None:
    # The first read populates Redis; a direct row change bypasses the cache, so the
    # second read must still return the cached value.
    product_id = await _create_product(admin_client)
    first = await _get_product(admin_client, product_id)

    async def change_stock(session: AsyncSession) -> None:
        product = await session.get(Product, product_id)
        assert product is not None
        product.available_stock = 1

    await integration_test.execute_db(change_stock)

    second = await _get_product(admin_client, product_id)
    assert second["available_stock"] == first["available_stock"] == 5


async def should_return_updated_product_when_product_is_updated_after_cached_read(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)
    await _get_product(admin_client, product_id)

    update = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}", json=_update_payload("Renamed tea")
    )

    assert update.status_code == HTTPStatus.NO_CONTENT
    assert (await _get_product(admin_client, product_id))["name"] == "Renamed tea"


async def should_return_reduced_stock_when_stock_is_debited_after_cached_read(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)
    await _get_product(admin_client, product_id)

    debit = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}/debit-stock", json={"quantity": 2}
    )

    assert debit.status_code == HTTPStatus.NO_CONTENT
    assert (await _get_product(admin_client, product_id))["available_stock"] == 3
