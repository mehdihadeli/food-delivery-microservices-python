from http import HTTPStatus
from typing import Any

import httpx

PRODUCTS_URL = "/api/v1/products"


def _create_payload(name: str) -> dict[str, Any]:
    return {
        "name": name,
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


async def _create_product(admin_client: httpx.AsyncClient, name: str) -> int:
    response = await admin_client.post(PRODUCTS_URL, json=_create_payload(name))
    assert response.status_code == HTTPStatus.CREATED
    product_id: int = response.json()["id"]
    return product_id


async def should_return_matching_products_when_filtering_by_name(
    admin_client: httpx.AsyncClient,
) -> None:
    matching_id = await _create_product(admin_client, "Quasar phone")
    await _create_product(admin_client, "Green tea")

    response = await admin_client.get(PRODUCTS_URL, params={"filters": "name@=Quasar"})

    assert response.status_code == HTTPStatus.OK
    body = response.json()
    assert matching_id in [item["id"] for item in body["items"]]
    assert all("Quasar" in item["name"] for item in body["items"])


async def should_return_total_items_across_pages_when_paging(
    admin_client: httpx.AsyncClient,
) -> None:
    await _create_product(admin_client, "Paged lamp one")
    await _create_product(admin_client, "Paged lamp two")

    response = await admin_client.get(
        PRODUCTS_URL, params={"filters": "name@=Paged lamp", "pageSize": 1}
    )

    body = response.json()
    assert response.status_code == HTTPStatus.OK
    assert body["total_items"] == 2
    assert len(body["items"]) == 1
    assert body["page_number"] == 1
    assert body["page_size"] == 1


async def should_return_items_sorted_by_name_when_sort_order_is_given(
    admin_client: httpx.AsyncClient,
) -> None:
    await _create_product(admin_client, "Sorted bravo")
    await _create_product(admin_client, "Sorted alpha")

    response = await admin_client.get(
        PRODUCTS_URL, params={"filters": "name@=Sorted", "sortOrder": "name"}
    )

    names = [item["name"] for item in response.json()["items"]]
    assert names == sorted(names)


async def should_return_newest_first_when_no_sort_order_is_given(
    admin_client: httpx.AsyncClient,
) -> None:
    await _create_product(admin_client, "Recency older")
    newer_id = await _create_product(admin_client, "Recency newer")

    response = await admin_client.get(PRODUCTS_URL, params={"filters": "name@=Recency"})

    assert response.json()["items"][0]["id"] == newer_id


async def should_return_same_items_in_same_order_when_page_is_requested_twice(
    admin_client: httpx.AsyncClient,
) -> None:
    await _create_product(admin_client, "Stable mug one")
    await _create_product(admin_client, "Stable mug two")
    params = {"filters": "name@=Stable mug", "pageSize": 2}

    first = await admin_client.get(PRODUCTS_URL, params=params)
    second = await admin_client.get(PRODUCTS_URL, params=params)

    assert first.json()["items"] == second.json()["items"]


async def should_return_unprocessable_entity_when_filter_field_is_unknown(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.get(PRODUCTS_URL, params={"filters": "color==red"})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "color" in response.text


async def should_return_unprocessable_entity_when_sort_field_is_unknown(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.get(PRODUCTS_URL, params={"sortOrder": "color"})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def should_return_unprocessable_entity_when_page_number_is_below_one(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.get(PRODUCTS_URL, params={"pageNumber": 0})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def should_return_unprocessable_entity_when_page_size_exceeds_maximum(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.get(PRODUCTS_URL, params={"pageSize": 101})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
