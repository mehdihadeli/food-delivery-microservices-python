from collections.abc import Iterator

import httpx
import pytest

from platform_testing import FakeHttpServer
from platform_testing.containers import request_access_token

OIDC_ENDPOINT_PATH = "/realms/test-realm/protocol/openid-connect/token"
# Fake values for the local fake server only; they are not credentials.
FAKE_CLIENT_SECRET = "fake-client-secret"  # noqa: S105
FAKE_PASSWORD = "fake-user-password"  # noqa: S105
WRONG_PASSWORD = "fake-wrong-password"  # noqa: S105


@pytest.fixture
def server() -> Iterator[FakeHttpServer]:
    fake_server = FakeHttpServer().start()
    try:
        yield fake_server
    finally:
        fake_server.stop()


async def should_return_access_token_when_password_grant_succeeds(server: FakeHttpServer) -> None:
    server.stub("POST", OIDC_ENDPOINT_PATH, json={"access_token": "abc.def.ghi"})

    bearer_value = await request_access_token(
        server_url=server.url.rstrip("/"),
        realm="test-realm",
        client_id="client",
        client_secret=FAKE_CLIENT_SECRET,
        username="app-user",
        password=FAKE_PASSWORD,
    )

    assert bearer_value == "abc.def.ghi"
    form = server.requests_to(OIDC_ENDPOINT_PATH, "POST")[0].form
    assert form["grant_type"] == "password"
    assert form["username"] == "app-user"


async def should_raise_http_error_when_keycloak_rejects_credentials(server: FakeHttpServer) -> None:
    server.stub("POST", OIDC_ENDPOINT_PATH, status=401, json={"error": "invalid_grant"})

    with pytest.raises(httpx.HTTPStatusError):
        await request_access_token(
            server_url=server.url.rstrip("/"),
            realm="test-realm",
            client_id="client",
            client_secret=FAKE_CLIENT_SECRET,
            username="app-user",
            password=WRONG_PASSWORD,
        )


async def should_raise_runtime_error_when_response_has_no_token(server: FakeHttpServer) -> None:
    server.stub("POST", OIDC_ENDPOINT_PATH, json={})

    with pytest.raises(RuntimeError, match="no access token"):
        await request_access_token(
            server_url=server.url.rstrip("/"),
            realm="test-realm",
            client_id="client",
            client_secret=FAKE_CLIENT_SECRET,
            username="app-user",
            password=FAKE_PASSWORD,
        )
