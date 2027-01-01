import httpx
import pytest
from fastapi import FastAPI

from platform_web import CorsOptions, add_default_cors


def client_for(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def create_app(environment: str, options: CorsOptions | None = None) -> FastAPI:
    app = FastAPI()

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "yes"}

    add_default_cors(app, environment=environment, options=options)
    return app


async def should_allow_any_origin_when_environment_is_development() -> None:
    async with client_for(create_app("Development")) as client:
        response = await client.get("/ping", headers={"Origin": "https://anything.example"})

    assert response.headers["access-control-allow-origin"] == "*"


async def should_allow_configured_origin_when_environment_is_production() -> None:
    options = CorsOptions(allowed_origins=["https://shop.example"])
    async with client_for(create_app("Production", options)) as client:
        allowed = await client.get("/ping", headers={"Origin": "https://shop.example"})
        denied = await client.get("/ping", headers={"Origin": "https://evil.example"})

    assert allowed.headers["access-control-allow-origin"] == "https://shop.example"
    assert "access-control-allow-origin" not in denied.headers


def should_fail_when_production_has_no_allowed_origins() -> None:
    with pytest.raises(ValueError, match="allowed_origins"):
        create_app("Production", CorsOptions(allowed_origins=[]))


def should_read_origins_from_environment_when_options_are_created(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", '["https://a.example"]')

    assert CorsOptions().allowed_origins == ["https://a.example"]
