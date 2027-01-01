from http import HTTPStatus
from typing import Any

import httpx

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


async def _create_product(admin_client: httpx.AsyncClient) -> int:
    response = await admin_client.post(PRODUCTS_URL, json=_create_payload())
    assert response.status_code == HTTPStatus.CREATED
    product_id: int = response.json()["id"]
    return product_id


async def _read_available_stock(admin_client: httpx.AsyncClient, product_id: int) -> int:
    response = await admin_client.get(f"{PRODUCTS_URL}/{product_id}")
    assert response.status_code == HTTPStatus.OK
    available: int = response.json()["product"]["available_stock"]
    return available


async def should_return_no_content_and_persist_new_stock_when_quantity_is_positive(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}/replenish-stock", json={"quantity": 10}
    )

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert await _read_available_stock(admin_client, product_id) == 15


async def should_return_not_found_when_product_does_not_exist(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.post(
        f"{PRODUCTS_URL}/999999/replenish-stock", json={"quantity": 1}
    )

    assert response.status_code == HTTPStatus.NOT_FOUND


async def should_return_conflict_and_keep_stock_when_new_stock_exceeds_maximum(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}/replenish-stock", json={"quantity": 20}
    )

    assert response.status_code == HTTPStatus.CONFLICT
    assert await _read_available_stock(admin_client, product_id) == 5


async def should_return_bad_request_when_quantity_is_not_positive(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}/replenish-stock", json={"quantity": 0}
    )

    assert response.status_code == HTTPStatus.BAD_REQUEST
