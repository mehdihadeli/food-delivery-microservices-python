"""Applies configure_web_defaults to the food e-shop app and calls it in-process."""

import httpx
from fastapi import FastAPI

from platform_web import RateLimitOptions, configure_web_defaults


def create_app() -> FastAPI:
    app = FastAPI(title="Food e-shop menu")
    configure_web_defaults(
        app,
        environment="Development",
        rate_limit=RateLimitOptions(limit=4, period_ms=60_000),
    )

    @app.get("/menu/{restaurant_id}")
    async def menu(restaurant_id: str) -> dict[str, object]:
        return {"restaurant": restaurant_id, "items": ["Margherita", "Sparkling water"]}

    @app.get("/menu-broken/{restaurant_id}")
    async def broken_menu(restaurant_id: str) -> dict[str, object]:
        message = f"menu database lookup failed for {restaurant_id}"
        raise RuntimeError(message)

    return app


async def run_demo() -> None:
    app = create_app()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # The error request runs first so it is not blocked by the rate limit used below.
        response = await client.get("/menu-broken/pizza-palace")
        print(f"broken menu: {response.status_code} {response.headers.get('content-type')}")  # noqa: T201
        # Development includes a stack trace in problem details; print only the public fields.
        problem = response.json()
        print(f"  title={problem['title']} detail={problem['detail']}")  # noqa: T201

        for index in range(1, 5):
            response = await client.get("/menu/pizza-palace")
            print(f"request {index}: {response.status_code}")  # noqa: T201
