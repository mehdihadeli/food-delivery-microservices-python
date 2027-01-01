from collections.abc import Iterator

import httpx
import pytest

from platform_testing import FakeHttpServer


@pytest.fixture
def server() -> Iterator[FakeHttpServer]:
    fake_server = FakeHttpServer().start()
    try:
        yield fake_server
    finally:
        fake_server.stop()


async def should_answer_with_stubbed_json_when_request_matches(server: FakeHttpServer) -> None:
    server.stub("GET", "/products/1", status=201, json={"id": 1}, headers={"x-test": "yes"})

    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.get(server.url_for("/products/1"))

    assert response.status_code == 201
    assert response.json() == {"id": 1}
    assert response.headers["x-test"] == "yes"


async def should_answer_with_raw_body_when_body_is_stubbed(server: FakeHttpServer) -> None:
    server.stub("POST", "/echo", body="pong")

    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.post(server.url_for("/echo"), content=b"ping")

    assert response.text == "pong"


async def should_match_query_parameters_when_stub_declares_them(server: FakeHttpServer) -> None:
    server.stub("GET", "/search", json={"hit": True}, query={"q": "pizza"})

    async with httpx.AsyncClient(trust_env=False) as client:
        hit = await client.get(server.url_for("/search"), params={"q": "pizza"})
        miss = await client.get(server.url_for("/search"), params={"q": "other"})

    assert hit.json() == {"hit": True}
    assert miss.status_code != 200


async def should_record_requests_when_server_is_called(server: FakeHttpServer) -> None:
    server.stub("GET", "/a", json={})

    async with httpx.AsyncClient(trust_env=False) as client:
        await client.get(server.url_for("/a"))
        await client.get(server.url_for("/a"))

    assert len(server.requests_to("/a", "GET")) == 2
    server.assert_called("/a", method="GET", times=2)
    server.assert_called("/a")


async def should_fail_when_expected_call_count_differs(server: FakeHttpServer) -> None:
    server.stub("GET", "/a", json={})

    async with httpx.AsyncClient(trust_env=False) as client:
        await client.get(server.url_for("/a"))

    with pytest.raises(AssertionError, match="2 time"):
        server.assert_called("/a", times=2)
    with pytest.raises(AssertionError, match="at least once"):
        server.assert_called("/never")


async def should_forget_stubs_and_requests_when_reset(server: FakeHttpServer) -> None:
    server.stub("GET", "/a", json={})
    async with httpx.AsyncClient(trust_env=False) as client:
        await client.get(server.url_for("/a"))

        server.reset()
        assert server.requests_to("/a") == []
        response = await client.get(server.url_for("/a"))

    assert response.status_code != 200


def should_expose_base_url_without_trailing_slash(server: FakeHttpServer) -> None:
    assert server.url.startswith("http://127.0.0.1:")
    assert not server.url.endswith("/")
