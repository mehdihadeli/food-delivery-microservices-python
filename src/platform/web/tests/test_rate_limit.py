import asyncio

import httpx
from fastapi import FastAPI

from platform_web import (
    FixedWindowRateLimiter,
    RateLimitOptions,
    add_rate_limiting,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


async def should_reject_when_limit_is_reached_inside_window() -> None:
    clock = FakeClock()
    limiter = FixedWindowRateLimiter(limit=2, period_seconds=10, clock=clock, sleep=clock.sleep)

    first = await limiter.acquire("a")
    second = await limiter.acquire("a")
    third = await limiter.acquire("a")

    assert first.acquired
    assert second.acquired
    assert not third.acquired
    assert third.retry_after_seconds == 10


async def should_partition_permits_when_keys_differ() -> None:
    clock = FakeClock()
    limiter = FixedWindowRateLimiter(limit=1, period_seconds=10, clock=clock, sleep=clock.sleep)

    assert (await limiter.acquire("a")).acquired
    assert (await limiter.acquire("b")).acquired


async def should_grant_again_when_window_has_elapsed() -> None:
    clock = FakeClock()
    limiter = FixedWindowRateLimiter(limit=1, period_seconds=10, clock=clock, sleep=clock.sleep)
    await limiter.acquire("a")

    clock.now = 10

    assert (await limiter.acquire("a")).acquired


async def should_wait_for_next_window_when_queue_has_room() -> None:
    clock = FakeClock()
    limiter = FixedWindowRateLimiter(
        limit=1, period_seconds=10, queue_limit=1, clock=clock, sleep=clock.sleep
    )
    await limiter.acquire("a")

    queued = await limiter.acquire("a")

    assert queued.acquired
    assert clock.now == 10


async def should_reject_when_queue_is_full() -> None:
    limiter = FixedWindowRateLimiter(limit=1, period_seconds=60, queue_limit=1)
    await limiter.acquire("a")
    waiting = asyncio.create_task(limiter.acquire("a"))
    await asyncio.sleep(0)

    overflow = await limiter.acquire("a")
    waiting.cancel()

    assert not overflow.acquired


def create_app(options: RateLimitOptions) -> FastAPI:
    app = FastAPI()

    @app.get("/ping")
    async def ping() -> dict[str, str]:
        return {"ok": "yes"}

    add_rate_limiting(app, options)
    return app


async def should_return_429_problem_when_client_exceeds_limit() -> None:
    app = create_app(RateLimitOptions(limit=1, period_ms=60_000))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        first = await c.get("/ping")
        second = await c.get("/ping")

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["content-type"] == "application/problem+json"
    assert int(second.headers["retry-after"]) >= 1
    assert second.json()["instance"] == "GET /ping"


async def should_ignore_forwarded_header_when_it_is_not_trusted() -> None:
    app = create_app(RateLimitOptions(limit=1, period_ms=60_000))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        await c.get("/ping", headers={"X-Forwarded-For": "1.1.1.1"})
        second = await c.get("/ping", headers={"X-Forwarded-For": "2.2.2.2"})

    assert second.status_code == 429


async def should_partition_by_forwarded_header_when_it_is_trusted() -> None:
    app = create_app(RateLimitOptions(limit=1, period_ms=60_000, trust_forwarded_for=True))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        first = await c.get("/ping", headers={"X-Forwarded-For": "1.1.1.1, 9.9.9.9"})
        other = await c.get("/ping", headers={"X-Forwarded-For": "2.2.2.2"})
        repeat = await c.get("/ping", headers={"X-Forwarded-For": "1.1.1.1"})

    assert first.status_code == 200
    assert other.status_code == 200
    assert repeat.status_code == 429


async def should_not_limit_when_rate_limiting_is_disabled() -> None:
    app = create_app(RateLimitOptions(enabled=False, limit=1))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        statuses = [(await c.get("/ping")).status_code for _ in range(3)]

    assert statuses == [200, 200, 200]
