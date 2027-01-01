"""Keycloak authorization for Catalogs routes: 401 for bad tokens, 403 for missing roles."""

import pytest
from fastapi.testclient import TestClient

from platform_testing.auth import FakeJwtIssuer


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _roles(*roles: str) -> dict[str, object]:
    return {"realm_access": {"roles": list(roles)}}


def should_return_401_when_no_token_is_sent(guarded_client: TestClient) -> None:
    response = guarded_client.get("/read")

    assert response.status_code == 401


def should_return_401_when_signature_is_invalid(
    guarded_client: TestClient,
) -> None:
    # A token signed by a different key must not be accepted by the validator.
    forged = FakeJwtIssuer().issue(claims=_roles("admin"))

    response = guarded_client.get("/read", headers=_bearer(forged))

    assert response.status_code == 401


def should_return_401_when_audience_is_wrong(
    guarded_client: TestClient, issuer: FakeJwtIssuer
) -> None:
    token = issuer.issue(claims={**_roles("admin"), "aud": "another-client"})

    response = guarded_client.get("/read", headers=_bearer(token))

    assert response.status_code == 401


def should_return_401_when_token_is_expired(
    guarded_client: TestClient, issuer: FakeJwtIssuer
) -> None:
    token = issuer.issue(claims=_roles("admin"), expires_in=-300)

    response = guarded_client.get("/read", headers=_bearer(token))

    assert response.status_code == 401


def should_return_403_when_reader_calls_write_route(
    guarded_client: TestClient, issuer: FakeJwtIssuer
) -> None:
    token = issuer.issue(claims=_roles("catalogs:read"))

    response = guarded_client.post("/write", headers=_bearer(token))

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["catalogs:write", "catalogs:read-write", "admin"])
def should_allow_write_when_caller_has_write_role(
    guarded_client: TestClient, issuer: FakeJwtIssuer, role: str
) -> None:
    token = issuer.issue(claims=_roles(role))

    response = guarded_client.post("/write", headers=_bearer(token))

    assert response.status_code == 200


@pytest.mark.parametrize("role", ["catalogs:read", "catalogs:read-write", "admin"])
def should_allow_read_when_caller_has_read_role(
    guarded_client: TestClient, issuer: FakeJwtIssuer, role: str
) -> None:
    token = issuer.issue(claims=_roles(role))

    response = guarded_client.get("/read", headers=_bearer(token))

    assert response.status_code == 200


def should_return_200_when_alive_is_called_anonymously(guarded_client: TestClient) -> None:
    response = guarded_client.get("/alive")

    assert response.status_code == 200
