from http import HTTPStatus
from typing import Any

import httpx

PRODUCTS_URL = "/api/v1/products"


def _create_payload() -> dict[str, Any]:
    return {
        "name": "Oolong tea",
        "price": "4.25",
        "available_stock": 2,
        "restock_threshold": 1,
        "max_stock_threshold": 10,
        "size": "L",
        "color": "red",
        "product_type": "grocery_product",
        "width": 1,
        "height": 2,
        "depth": 3,
        "category_id": 1,
        "supplier_id": 1,
        "brand_id": 1,
    }


def _update_payload() -> dict[str, Any]:
    return {
        "name": "Black tea",
        "description": "Updated description",
        "price": "5.00",
        "restock_threshold": 1,
        "max_stock_threshold": 10,
        "size": "L",
        "color": "red",
        "product_type": "grocery_product",
        "status": "available",
        "width": 1,
        "height": 2,
        "depth": 3,
        "category_id": 1,
        "supplier_id": 1,
        "brand_id": 1,
    }


async def _create_product(admin_client: httpx.AsyncClient) -> int:
    created = await admin_client.post(PRODUCTS_URL, json=_create_payload())
    assert created.status_code == HTTPStatus.CREATED
    product_id: int = created.json()["id"]
    return product_id


async def should_create_and_retrieve_product_when_writer_is_authorized(
    live_admin_client: httpx.AsyncClient,
) -> None:
    created = await live_admin_client.post(PRODUCTS_URL, json=_create_payload())
    assert created.status_code == HTTPStatus.CREATED
    product_id = created.json()["id"]
    assert created.headers["location"].endswith(f"{PRODUCTS_URL}/{product_id}")

    response = await live_admin_client.get(f"{PRODUCTS_URL}/{product_id}")
    assert response.status_code == HTTPStatus.OK
    product = response.json()["product"]
    assert product["id"] == product_id
    assert product["name"] == "Oolong tea"
    assert product["available_stock"] == 2


async def should_persist_changes_when_product_is_updated(
    live_admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(live_admin_client)

    updated = await live_admin_client.post(f"{PRODUCTS_URL}/{product_id}", json=_update_payload())
    assert updated.status_code == HTTPStatus.NO_CONTENT

    product = (await live_admin_client.get(f"{PRODUCTS_URL}/{product_id}")).json()["product"]
    assert product["name"] == "Black tea"
    assert product["price"] == "5.00"


async def should_persist_stock_when_stock_is_debited(
    live_admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(live_admin_client)

    debited = await live_admin_client.post(
        f"{PRODUCTS_URL}/{product_id}/debit-stock", json={"quantity": 1}
    )
    assert debited.status_code == HTTPStatus.NO_CONTENT

    product = (await live_admin_client.get(f"{PRODUCTS_URL}/{product_id}")).json()["product"]
    assert product["available_stock"] == 1


async def should_return_unauthorized_when_request_is_anonymous(
    live_client: httpx.AsyncClient,
) -> None:
    response = await live_client.get(f"{PRODUCTS_URL}/1")

    assert response.status_code == HTTPStatus.UNAUTHORIZED


async def should_return_forbidden_when_reader_creates_product(
    live_user_client: httpx.AsyncClient,
) -> None:
    response = await live_user_client.post(PRODUCTS_URL, json=_create_payload())

    assert response.status_code == HTTPStatus.FORBIDDEN


async def should_return_not_found_when_product_is_missing(
    live_admin_client: httpx.AsyncClient,
) -> None:
    response = await live_admin_client.get(f"{PRODUCTS_URL}/999999")

    assert response.status_code == HTTPStatus.NOT_FOUND


async def should_return_conflict_when_debit_exceeds_stock(
    live_admin_client: httpx.AsyncClient,
) -> None:
    product_id = await _create_product(live_admin_client)

    response = await live_admin_client.post(
        f"{PRODUCTS_URL}/{product_id}/debit-stock", json={"quantity": 10}
    )

    assert response.status_code == HTTPStatus.CONFLICT
