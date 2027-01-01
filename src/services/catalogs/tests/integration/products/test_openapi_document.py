from http import HTTPStatus
from typing import Any

import httpx

PRODUCTS_PREFIX = "/api/v1/products"

# Documented problem responses per route, keyed by OpenAPI path and method.
DOCUMENTED_ROUTES: dict[tuple[str, str], set[str]] = {
    (f"{PRODUCTS_PREFIX}/{{product_id}}", "post"): {"400", "404", "422"},
    (f"{PRODUCTS_PREFIX}/{{product_id}}/debit-stock", "post"): {"400", "404", "409"},
    (f"{PRODUCTS_PREFIX}/{{product_id}}/replenish-stock", "post"): {"400", "404", "409"},
}


async def _fetch_openapi(guest_client: httpx.AsyncClient) -> dict[str, Any]:
    response = await guest_client.get("/openapi.json")
    assert response.status_code == HTTPStatus.OK
    schema: dict[str, Any] = response.json()
    return schema


async def should_list_problem_responses_for_each_route_when_openapi_is_generated(
    guest_client: httpx.AsyncClient,
) -> None:
    schema = await _fetch_openapi(guest_client)

    for (path, method), expected_codes in DOCUMENTED_ROUTES.items():
        documented = set(schema["paths"][path][method]["responses"])
        assert expected_codes <= documented, (
            f"{method.upper()} {path} missing {expected_codes - documented}"
        )


async def should_reference_problem_details_model_when_openapi_is_generated(
    guest_client: httpx.AsyncClient,
) -> None:
    schema = await _fetch_openapi(guest_client)

    response_404 = schema["paths"][f"{PRODUCTS_PREFIX}/{{product_id}}/debit-stock"]["post"][
        "responses"
    ]["404"]
    content = response_404["content"]["application/problem+json"]
    assert content["schema"]["$ref"].endswith("/ProblemDetails")
