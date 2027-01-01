"""Fixtures for Catalogs authorization tests.

A minimal app is guarded by the real role dependencies.
"""

from collections.abc import Iterator

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from catalogs.shared.extensions.host_application_builder.authorization import (
    CATALOGS_CLIENT_ID,
    CATALOGS_READ,
    CATALOGS_WRITE,
)
from platform_security import KeycloakOptions, add_security
from platform_testing.auth import FakeJwtIssuer
from platform_web import add_problem_details


@pytest.fixture
def issuer() -> FakeJwtIssuer:
    """Signs tokens for the Catalogs audience using the same issuer URL and realm as production."""
    return FakeJwtIssuer(
        KeycloakOptions(
            server_url="http://keycloak.test",
            realm="food-delivery-microservices",
            audience=CATALOGS_CLIENT_ID,
            client_id=CATALOGS_CLIENT_ID,
        )
    )


@pytest.fixture
def guarded_client(issuer: FakeJwtIssuer) -> Iterator[TestClient]:
    """Routes guarded with the same dependencies as Catalogs, plus an anonymous liveness probe."""
    app = FastAPI()
    add_problem_details(app)
    add_security(app, validator=issuer.validator())

    router = APIRouter()

    @router.get("/read", dependencies=[CATALOGS_READ])
    async def read() -> dict[str, str]:
        return {"status": "read"}

    @router.post("/write", dependencies=[CATALOGS_WRITE])
    async def write() -> dict[str, str]:
        return {"status": "written"}

    @router.get("/alive")
    async def alive() -> dict[str, str]:
        return {"status": "alive"}

    app.include_router(router)
    with TestClient(app) as client:
        yield client
