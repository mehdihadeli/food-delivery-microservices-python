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


def _update_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Black tea",
        "description": "Updated description",
        "price": "12.25",
        "restock_threshold": 4,
        "max_stock_threshold": 30,
        "size": "L",
        "color": "red",
        "product_type": "food",
        "status": "available",
        "width": 4,
        "height": 5,
        "depth": 6,
        "category_id": 1,
        "supplier_id": 1,
        "brand_id": 1,
    }
    return payload | overrides


async def _create_product(admin_client: httpx.AsyncClient) -> int:
    response = await admin_client.post(PRODUCTS_URL, json=_create_payload())
    assert response.status_code == HTTPStatus.CREATED
    product_id: int = response.json()["id"]
    return product_id


async def should_return_no_content_and_persist_changes_when_request_is_valid(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(f"{PRODUCTS_URL}/{product_id}", json=_update_payload())

    assert response.status_code == HTTPStatus.NO_CONTENT
    read = await admin_client.get(f"{PRODUCTS_URL}/{product_id}")
    product = read.json()["product"]
    assert product["name"] == "Black tea"
    assert product["size"] == "L"
    assert product["restock_threshold"] == 4
    assert product["max_stock_threshold"] == 30


async def should_return_no_content_when_restock_threshold_exceeds_previous_maximum(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}",
        json=_update_payload(restock_threshold=25, max_stock_threshold=40),
    )

    assert response.status_code == HTTPStatus.NO_CONTENT


async def should_return_not_found_when_product_does_not_exist(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.post(f"{PRODUCTS_URL}/999999", json=_update_payload())

    assert response.status_code == HTTPStatus.NOT_FOUND


async def should_return_not_found_when_category_does_not_exist(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}", json=_update_payload(category_id=999_999)
    )

    assert response.status_code == HTTPStatus.NOT_FOUND


async def should_return_unprocessable_entity_when_restock_threshold_exceeds_maximum(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}",
        json=_update_payload(restock_threshold=50, max_stock_threshold=30),
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def should_return_bad_request_when_price_is_not_positive(
    admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(admin_client)

    response = await admin_client.post(
        f"{PRODUCTS_URL}/{product_id}", json=_update_payload(price="0")
    )

    assert response.status_code == HTTPStatus.BAD_REQUEST
