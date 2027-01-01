"""Builds the food e-shop app with DOCS_DISABLED and use_openapi, then probes it in-process."""

import httpx
from fastapi import FastAPI

from platform_openapi import DOCS_DISABLED, OpenApiOptions, use_openapi


def create_app(environment: str) -> FastAPI:
    app = FastAPI(title="Food e-shop orders", **DOCS_DISABLED)

    @app.get("/restaurants/{restaurant_id}", tags=["Restaurants"], summary="Get a restaurant")
    async def get_restaurant(restaurant_id: str) -> dict[str, str]:
        return {"id": restaurant_id, "name": "Pizza Palace"}

    use_openapi(app, options=OpenApiOptions(title="Food e-shop orders"), environment=environment)
    return app


async def probe(app: FastAPI, paths: tuple[str, ...]) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for path in paths:
            response = await client.get(path)
            print(f"  GET {path:<28} {response.status_code}")  # noqa: T201


async def run_demo() -> None:
    development = create_app(environment="Development")
    documented = sorted(development.openapi()["paths"])
    print("Development:")  # noqa: T201
    print(f"  documented paths: {documented}")  # noqa: T201
    await probe(development, ("/", "/swagger", "/scalar"))

    production = create_app(environment="Production")
    print("Production:")  # noqa: T201
    await probe(production, ("/", "/swagger", "/scalar", "/openapi/v1.json"))
