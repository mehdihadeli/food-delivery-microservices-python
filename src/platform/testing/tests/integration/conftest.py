"""A small real application (PostgreSQL, Redis, Keycloak-style auth) that exercises the fixtures."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from platform_caching.options import CacheOptions
from platform_persistence_postgres.options import PostgresOptions
from platform_security import (
    CurrentPrincipal,
    KeycloakOptions,
    TokenValidator,
    add_security,
    require_roles,
)
from platform_testing import ApplicationDefinition, SharedFixture
from platform_web.problem_details import add_problem_details


class ItemCreate(BaseModel):
    name: str


def build_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        connection_string = PostgresOptions().connection_string
        assert connection_string is not None
        engine = create_async_engine(connection_string.get_secret_value())
        redis_url = CacheOptions().redis.connection_url
        assert redis_url is not None
        redis: Redis = Redis.from_url(redis_url.get_secret_value())
        async with engine.begin() as connection:
            await connection.execute(
                text("CREATE TABLE IF NOT EXISTS items (id SERIAL PRIMARY KEY, name TEXT NOT NULL)")
            )
        app.state.engine = engine
        app.state.redis = redis
        try:
            yield
        finally:
            await redis.aclose()
            await engine.dispose()

    app = FastAPI(lifespan=lifespan)
    add_problem_details(app)
    add_security(app, validator=TokenValidator(KeycloakOptions()))

    def engine_of(request: Request) -> AsyncEngine:
        return request.app.state.engine

    Engine = Annotated[AsyncEngine, Depends(engine_of)]  # noqa: N806

    @app.post("/items", status_code=201)
    async def create_item(item: ItemCreate, engine: Engine, request: Request) -> dict[str, int]:
        async with engine.begin() as connection:
            result = await connection.execute(
                text("INSERT INTO items (name) VALUES (:name) RETURNING id"), {"name": item.name}
            )
            item_id = result.scalar_one()
        await request.app.state.redis.incr("created")
        return {"id": item_id}

    @app.get("/items")
    async def list_items(engine: Engine) -> list[str]:
        async with engine.connect() as connection:
            result = await connection.execute(text("SELECT name FROM items ORDER BY id"))
            return list(result.scalars())

    @app.get("/created")
    async def created(request: Request) -> dict[str, int]:
        return {"count": int(await request.app.state.redis.get("created") or 0)}

    @app.get("/me")
    async def me(principal: CurrentPrincipal) -> dict[str, str | None]:
        return {"sub": principal.subject, "username": principal.username}

    @app.get("/admin", dependencies=[Depends(require_roles("admin"))])
    async def admin() -> dict[str, bool]:
        return {"ok": True}

    return app


async def seed_item(shared: SharedFixture) -> None:
    engine: AsyncEngine = shared.factory.app.state.engine
    async with engine.begin() as connection:
        await connection.execute(text("INSERT INTO items (name) VALUES ('seeded')"))


@pytest.fixture(scope="session")
def application_definition() -> ApplicationDefinition:
    return ApplicationDefinition(
        create_app=build_app, containers=("postgres", "redis"), seeders=(seed_item,)
    )


@pytest.fixture(scope="session")
def keycloak_realm_file() -> Path:
    """The project realm export, resolved from the repository root."""
    repository_root = Path(__file__).resolve().parents[5]
    return (
        repository_root
        / "deployments"
        / "docker-compose"
        / "configs"
        / "food-delivery-microservices-realm.json"
    )
