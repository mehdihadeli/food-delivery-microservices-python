import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from catalogs.products.exceptions import ProductNotFoundException
from catalogs.products.features.getting_product_by_id.v1.get_product_by_id import GetProductById
from platform_testing.shared_fixture import SharedFixture


async def should_report_healthy_when_application_and_dependencies_start(
    guest_client: httpx.AsyncClient,
) -> None:
    assert (await guest_client.get("/alive")).status_code == 200
    assert (await guest_client.get("/health")).status_code == 200


async def should_keep_liveness_when_database_is_unavailable(
    guest_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(_engine: AsyncEngine) -> AsyncConnection:
        message = "database unavailable"
        raise OSError(message)

    monkeypatch.setattr(AsyncEngine, "connect", unavailable)
    assert (await guest_client.get("/health")).status_code == 503
    assert (await guest_client.get("/alive")).status_code == 200


async def should_dispatch_query_when_product_is_missing(integration_test: SharedFixture) -> None:
    with pytest.raises(ProductNotFoundException):
        await integration_test.factory.send_query(GetProductById(id=1))
