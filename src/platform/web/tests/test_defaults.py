import httpx
from fastapi import FastAPI

from platform_core.exceptions import NotFoundException
from platform_web import RateLimitOptions, configure_web_defaults


async def should_apply_cors_to_error_responses_when_defaults_are_configured() -> None:
    app = FastAPI()
    configure_web_defaults(app, environment="Development")

    @app.get("/missing")
    async def missing() -> None:
        message = "nope"
        raise NotFoundException(message)

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/missing", headers={"Origin": "https://a.example"})

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["access-control-allow-origin"] == "*"


async def should_apply_cors_to_rate_limited_responses_when_defaults_are_configured() -> None:
    app = FastAPI()
    configure_web_defaults(
        app, environment="Test", rate_limit=RateLimitOptions(limit=1, period_ms=60_000)
    )

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "yes"}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        await c.get("/ping")
        limited = await c.get("/ping", headers={"Origin": "https://a.example"})

    assert limited.status_code == 429
    assert limited.headers["access-control-allow-origin"] == "*"
