import pytest
from fastapi import FastAPI

from platform_testing import FakeJwtIssuer, LiveServer, assert_response


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"pong": "ok"}

    return app


async def should_serve_requests_over_a_socket_when_server_is_started() -> None:
    async with LiveServer(_app()) as server:
        response = await server.guest_client().get("/ping")

    assert_response(response).has_status(200).has_json({"pong": "ok"})


async def should_send_bearer_token_when_client_is_created_for_a_user() -> None:
    async with LiveServer(_app(), jwt_issuer=FakeJwtIssuer()) as server:
        client = server.admin_client()

    assert client.headers["Authorization"].startswith("Bearer ")


async def should_fail_when_authenticated_client_is_requested_without_issuer() -> None:
    async with LiveServer(_app()) as server:
        with pytest.raises(RuntimeError, match="jwt_issuer"):
            server.admin_client()


async def should_refuse_base_url_when_server_is_not_started() -> None:
    with pytest.raises(RuntimeError, match="not started"):
        _ = LiveServer(_app()).base_url


async def should_forget_the_address_when_server_is_stopped() -> None:
    server = await LiveServer(_app()).start()
    assert server.base_url.startswith("http://127.0.0.1:")

    await server.stop()

    with pytest.raises(RuntimeError, match="not started"):
        _ = server.base_url
