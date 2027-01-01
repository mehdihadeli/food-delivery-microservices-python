from http import HTTPStatus
from typing import Any

import httpx

from catalogs.products.models import ProductView
from platform_testing.shared_fixture import SharedFixture

PRODUCTS_URL = "/api/v1/products"
VIEW_URL = "/api/v1/products/products-view"
VIEW_PAGE_SIZE = 100
NULL_SUPPLIER_PRODUCT_ID = 9_200_001
PAGING_FIRST_PRODUCT_ID = 9_200_010
PAGING_SECOND_PRODUCT_ID = 9_200_011
METADATA_FIRST_PRODUCT_ID = 9_200_020
METADATA_SECOND_PRODUCT_ID = 9_200_021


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


def _view_row(product_id: int, name: str, supplier_name: str | None) -> ProductView:
    return ProductView(
        product_id=product_id,
        product_name=name,
        category_id=1,
        category_name="Category view",
        supplier_id=1,
        supplier_name=supplier_name,
        brand_id=1,
        brand_name="Brand view",
    )


async def _get_page(admin_client: httpx.AsyncClient, page: int, page_size: int) -> dict[str, Any]:
    response = await admin_client.get(f"{VIEW_URL}/{page}/{page_size}")
    assert response.status_code == HTTPStatus.OK
    body: dict[str, Any] = response.json()
    return body


async def _all_items(admin_client: httpx.AsyncClient) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1
    while True:
        body = await _get_page(admin_client, page, VIEW_PAGE_SIZE)
        items.extend(body["items"])
        if not body["items"] or page * VIEW_PAGE_SIZE >= body["total_items"]:
            return items
        page += 1


async def should_return_created_product_with_category_and_supplier_names_when_product_is_created(
    admin_client: httpx.AsyncClient,
) -> None:
    create = await admin_client.post(PRODUCTS_URL, json=_create_payload("Created view product"))
    assert create.status_code == HTTPStatus.CREATED
    product_id: int = create.json()["id"]

    items = await _all_items(admin_client)

    match = next(item for item in items if item["product_id"] == product_id)
    assert match["product_name"] == "Created view product"
    assert match["category_name"]
    assert match["supplier_name"]


async def should_return_null_supplier_name_when_view_row_has_no_supplier(
    integration_test: SharedFixture,
    admin_client: httpx.AsyncClient,
) -> None:
    await integration_test.insert_db(
        _view_row(NULL_SUPPLIER_PRODUCT_ID, "Null supplier view", supplier_name=None)
    )

    items = await _all_items(admin_client)

    match = next(item for item in items if item["product_id"] == NULL_SUPPLIER_PRODUCT_ID)
    assert match["supplier_name"] is None


async def should_return_rows_ordered_by_name_then_id_when_paging(
    integration_test: SharedFixture,
    admin_client: httpx.AsyncClient,
) -> None:
    await integration_test.insert_db(
        _view_row(PAGING_SECOND_PRODUCT_ID, "Paging order view", supplier_name="Supplier")
    )
    await integration_test.insert_db(
        _view_row(PAGING_FIRST_PRODUCT_ID, "Paging order view", supplier_name="Supplier")
    )

    items = await _all_items(admin_client)

    keys = [(item["product_name"], item["product_id"]) for item in items]
    assert keys == sorted(keys)


async def should_return_requested_page_with_paging_metadata_when_page_is_requested(
    integration_test: SharedFixture,
    admin_client: httpx.AsyncClient,
) -> None:
    await integration_test.insert_db(
        _view_row(METADATA_FIRST_PRODUCT_ID, "Metadata view", supplier_name="Supplier")
    )
    await integration_test.insert_db(
        _view_row(METADATA_SECOND_PRODUCT_ID, "Metadata view", supplier_name="Supplier")
    )

    first = await _get_page(admin_client, 1, 1)
    second = await _get_page(admin_client, 2, 1)

    assert first["total_items"] >= 2
    assert second["total_items"] == first["total_items"]
    assert (first["page"], first["page_size"]) == (1, 1)
    assert (second["page"], second["page_size"]) == (2, 1)
    assert len(first["items"]) == 1
    assert len(second["items"]) == 1
    assert first["items"][0]["product_id"] != second["items"][0]["product_id"]


async def should_return_unprocessable_entity_when_page_is_below_one(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.get(f"{VIEW_URL}/0/10")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def should_return_unprocessable_entity_when_page_size_is_below_one(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.get(f"{VIEW_URL}/1/0")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
