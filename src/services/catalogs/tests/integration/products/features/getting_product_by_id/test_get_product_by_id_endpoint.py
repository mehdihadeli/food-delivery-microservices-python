from http import HTTPStatus

import httpx

PRODUCTS_URL = "/api/v1/products"


async def should_return_product_when_it_exists(admin_client: httpx.AsyncClient) -> None:
    created = await admin_client.post(
        PRODUCTS_URL,
        json={
            "name": "Oolong tea",
            "price": "4.25",
            "available_stock": 2,
            "restock_threshold": 1,
            "max_stock_threshold": 10,
            "size": "L",
            "color": "red",
            "product_type": "grocery_product",
            "width": 1,
            "height": 1,
            "depth": 1,
            "category_id": 1,
            "supplier_id": 1,
            "brand_id": 1,
        },
    )
    product_id = created.json()["id"]

    response = await admin_client.get(f"{PRODUCTS_URL}/{product_id}")

    assert response.status_code == HTTPStatus.OK
    product = response.json()["product"]
    assert product["id"] == product_id
    assert product["name"] == "Oolong tea"


async def should_return_not_found_when_product_does_not_exist(
    admin_client: httpx.AsyncClient,
) -> None:
    response = await admin_client.get(f"{PRODUCTS_URL}/999999")

    assert response.status_code == HTTPStatus.NOT_FOUND
