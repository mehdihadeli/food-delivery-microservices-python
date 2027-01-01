import httpx
from fastapi import FastAPI

from platform_web import CompressionOptions, add_compression


def create_app() -> FastAPI:
    app = FastAPI()

    @app.get("/big")
    async def big() -> dict[str, str]:
        return {"text": "a" * 5000}

    @app.get("/small")
    async def small() -> dict[str, str]:
        return {"text": "a"}

    add_compression(app, CompressionOptions(minimum_size=500))
    return app


async def should_compress_when_body_exceeds_minimum_size() -> None:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/big", headers={"Accept-Encoding": "gzip"})

    assert response.headers["content-encoding"] == "gzip"
    assert response.json() == {"text": "a" * 5000}


async def should_not_compress_when_body_is_small() -> None:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/small", headers={"Accept-Encoding": "gzip"})

    assert "content-encoding" not in response.headers
