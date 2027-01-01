from uuid import uuid4

import httpx
import pytest

from platform_core.messages import use_correlation_id
from platform_resiliency import (
    CORRELATION_ID_HEADER,
    CircuitOpenException,
    HttpClientOptions,
    PolicyOptions,
    ResiliencePipeline,
    RetryPolicyOptions,
    create_http_client,
)
from platform_resiliency.options import CircuitBreakerPolicyOptions


def build_client(handler: httpx.MockTransport, *, threshold: int = 100) -> httpx.AsyncClient:
    policy = PolicyOptions(
        retry=RetryPolicyOptions(
            count=2, initial_delay_seconds=0, maximum_delay_seconds=0, jitter_seconds=0
        ),
        circuit_breaker=CircuitBreakerPolicyOptions(exceptions_allowed_before_breaking=threshold),
    )
    return create_http_client(
        HttpClientOptions(base_address="http://catalog.local"),
        policy=policy,
        pipeline=ResiliencePipeline(policy),
        transport=handler,
    )


async def should_return_response_when_first_request_succeeds() -> None:
    calls: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json={"id": 1})

    async with build_client(httpx.MockTransport(handle)) as client:
        response = await client.get("/products/1")

    assert response.json() == {"id": 1}
    assert calls == ["http://catalog.local/products/1"]


async def should_retry_when_server_returns_service_unavailable() -> None:
    statuses = iter([503, 503, 200])
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(next(statuses), json={"ok": True})

    async with build_client(httpx.MockTransport(handle)) as client:
        response = await client.get("/products")

    assert response.status_code == 200
    assert calls == 3


async def should_return_last_response_when_retries_are_exhausted() -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500, json={"error": "boom"})

    async with build_client(httpx.MockTransport(handle)) as client:
        response = await client.get("/products")

    assert response.status_code == 500
    assert response.json() == {"error": "boom"}
    assert calls == 3  # first attempt + 2 retries


async def should_not_retry_when_server_returns_not_found() -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(404)

    async with build_client(httpx.MockTransport(handle)) as client:
        response = await client.get("/missing")

    assert response.status_code == 404
    assert calls == 1


async def should_retry_when_connection_fails() -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            message = "refused"
            raise httpx.ConnectError(message, request=request)
        return httpx.Response(200)

    async with build_client(httpx.MockTransport(handle)) as client:
        response = await client.get("/products")

    assert response.status_code == 200
    assert calls == 2


async def should_fail_fast_when_circuit_is_open_for_host() -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    async with build_client(httpx.MockTransport(handle), threshold=2) as client:
        # Two failures open the circuit, so the final retry is refused.
        with pytest.raises(CircuitOpenException):
            await client.get("/products")
        calls_after_first = calls
        with pytest.raises(CircuitOpenException):
            await client.get("/products")

    assert calls_after_first == 2
    assert calls == 2


async def should_propagate_correlation_id_when_context_has_one() -> None:
    seen: list[str | None] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get(CORRELATION_ID_HEADER))
        return httpx.Response(200)

    correlation_id = uuid4()
    async with build_client(httpx.MockTransport(handle)) as client:
        with use_correlation_id(correlation_id):
            await client.get("/products")
        await client.get("/products")

    assert seen == [str(correlation_id), None]


async def should_send_body_again_when_request_is_retried() -> None:
    bodies: list[bytes] = []

    def handle(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content)
        return httpx.Response(503 if len(bodies) == 1 else 201)

    async with build_client(httpx.MockTransport(handle)) as client:
        response = await client.post("/orders", json={"qty": 2})

    assert response.status_code == 201
    assert bodies[0] == bodies[1]
