"""Registers the food e-shop checks and exposes them through the health router."""

from dataclasses import dataclass

import httpx
from fastapi import FastAPI

from platform_health_check import (
    CallableCheck,
    HealthCheckOptions,
    HealthCheckService,
    SelfCheck,
    create_health_router,
)


@dataclass
class CatalogDatabase:
    """Stands in for the catalog database connection, which the demo can take offline."""

    available: bool = True

    async def ping(self) -> bool:
        return self.available


def create_app(database: CatalogDatabase) -> FastAPI:
    service = HealthCheckService(
        [
            SelfCheck(),
            CallableCheck("catalog-database", database.ping, tags=("ready",)),
        ]
    )
    # expire_after_seconds=0 disables the probe cache so each request reflects current state.
    options = HealthCheckOptions(expire_after_seconds=0)
    app = FastAPI(title="Food e-shop catalog")
    app.include_router(create_health_router(service, options))
    return app


async def run_demo() -> None:
    database = CatalogDatabase()
    app = create_app(database)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for label, path in (("readiness", "/health"), ("liveness", "/alive")):
            response = await client.get(path)
            print(f"{label:<10} {path:<8} {response.status_code} {response.text}")  # noqa: T201

        database.available = False
        print("catalog database taken offline")  # noqa: T201
        for label, path in (("readiness", "/health"), ("liveness", "/alive")):
            response = await client.get(path)
            print(f"{label:<10} {path:<8} {response.status_code} {response.text}")  # noqa: T201
