"""Domain errors map to 404, 409 and 422 through the platform problem-details handler."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from catalogs.brands.exceptions import BrandNotFoundException
from catalogs.categories.exceptions import CategoryNotFoundException
from catalogs.products.exceptions import (
    InsufficientStockException,
    MaxStockThresholdReachedException,
    ProductNotFoundException,
)
from catalogs.shared.exceptions import InvalidValueException
from catalogs.suppliers.exceptions import SupplierNotFoundException
from platform_web.problem_details import add_problem_details

pytestmark = pytest.mark.unit

ERRORS: dict[str, Exception] = {
    "brand": BrandNotFoundException(7),
    "category": CategoryNotFoundException(7),
    "supplier": SupplierNotFoundException(7),
    "product": ProductNotFoundException(7),
    "insufficient": InsufficientStockException(requested=5, available=3),
    "max": MaxStockThresholdReachedException(quantity=30, max_threshold=20),
    "invalid": InvalidValueException("bad value"),
}


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    add_problem_details(app, environment="Production")

    @app.get("/fail/{name}")
    async def fail(name: str) -> None:
        raise ERRORS[name]

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("brand", 404),
        ("category", 404),
        ("supplier", 404),
        ("product", 404),
        ("insufficient", 409),
        ("max", 409),
        ("invalid", 422),
    ],
)
async def should_return_status_when_domain_error_is_raised(
    client: httpx.AsyncClient, name: str, status: int
) -> None:
    response = await client.get(f"/fail/{name}")

    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.parametrize(
    ("name", "missing_id"),
    [("brand", "7"), ("category", "7"), ("supplier", "7"), ("product", "7")],
)
async def should_name_missing_id_when_reference_is_not_found(
    client: httpx.AsyncClient, name: str, missing_id: str
) -> None:
    response = await client.get(f"/fail/{name}")

    assert missing_id in response.json()["detail"]


def should_expose_quantities_when_stock_errors_are_raised() -> None:
    insufficient = InsufficientStockException(requested=5, available=3)
    reached = MaxStockThresholdReachedException(quantity=30, max_threshold=20)

    assert (insufficient.requested, insufficient.available) == (5, 3)
    assert (reached.quantity, reached.max_threshold) == (30, 20)
