"""Global per-client fixed-window rate limiting with optional queueing.

In-memory and per process, like the .NET ``AddRateLimiter`` fixed-window limiter: behind several
replicas each instance enforces its own window.
"""

import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from logging import getLogger

from fastapi import FastAPI
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from platform_web.problem_details import problem_response

logger = getLogger(__name__)

_UNKNOWN_CLIENT = "unknown"
_PURGE_THRESHOLD = 10_000


class RateLimitOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RATE_LIMIT_", env_nested_delimiter="__")

    enabled: bool = True
    limit: int = Field(default=100, ge=1, description="Requests allowed per window and client.")
    period_ms: int = Field(default=60_000, gt=0, description="Window length in milliseconds.")
    queue_limit: int = Field(
        default=0, ge=0, description="Requests per client allowed to wait for the next window."
    )
    # Trusting X-Forwarded-For lets callers pick their own partition key; enable it only behind a
    # proxy that overwrites the header.
    trust_forwarded_for: bool = False


@dataclass(frozen=True, slots=True)
class RateLimitLease:
    acquired: bool
    retry_after_seconds: float = 0.0


@dataclass(slots=True)
class _Window:
    start: float
    count: int = 0


class FixedWindowRateLimiter:
    """At most ``limit`` permits per ``period_seconds`` for every key."""

    def __init__(
        self,
        *,
        limit: int,
        period_seconds: float,
        queue_limit: int = 0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._limit = limit
        self._period = period_seconds
        self._queue_limit = queue_limit
        self._clock = clock
        self._sleep = sleep
        self._windows: dict[str, _Window] = {}
        self._queued: dict[str, int] = {}

    async def acquire(self, key: str) -> RateLimitLease:
        """Takes a permit; waits for the next window when queueing is allowed and room is left."""
        while True:
            now = self._clock()
            window = self._window_for(key, now)
            if window.count < self._limit:
                window.count += 1
                return RateLimitLease(acquired=True)

            retry_after = max(window.start + self._period - now, 0.0)
            queued = self._queued.get(key, 0)
            if queued >= self._queue_limit:
                return RateLimitLease(acquired=False, retry_after_seconds=retry_after)

            self._queued[key] = queued + 1
            try:
                await self._sleep(retry_after)
            finally:
                self._queued[key] -= 1
                if not self._queued[key]:
                    del self._queued[key]

    def _window_for(self, key: str, now: float) -> _Window:
        window = self._windows.get(key)
        if window is None or now - window.start >= self._period:
            if len(self._windows) >= _PURGE_THRESHOLD:
                self._purge(now)
            window = _Window(start=now)
            self._windows[key] = window
        return window

    def _purge(self, now: float) -> None:
        expired = [
            key
            for key, window in self._windows.items()
            if now - window.start >= self._period and key not in self._queued
        ]
        for key in expired:
            del self._windows[key]


class RateLimitMiddleware:
    """Answers ``429`` problem details with ``Retry-After`` once a client exhausts its permits."""

    def __init__(
        self, app: ASGIApp, *, limiter: FixedWindowRateLimiter, trust_forwarded_for: bool = False
    ) -> None:
        self.app = app
        self._limiter = limiter
        self._trust_forwarded_for = trust_forwarded_for

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return

        lease = await self._limiter.acquire(self._client_key(scope))
        if lease.acquired:
            await self.app(scope, receive, send)
            return

        logger.warning("Rate limit exceeded for %s", self._client_key(scope))
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1013})
            return
        response = problem_response(
            HTTPStatus.TOO_MANY_REQUESTS,
            detail="Too many requests. Try again later.",
            instance=f"{scope['method']} {scope['path']}",
            headers={"Retry-After": str(max(math.ceil(lease.retry_after_seconds), 1))},
        )
        await response(scope, receive, send)

    def _client_key(self, scope: Scope) -> str:
        if self._trust_forwarded_for:
            forwarded = Headers(scope=scope).get("x-forwarded-for")
            if forwarded:
                return forwarded.split(",")[0].strip()
        client = scope.get("client")
        return client[0] if client else _UNKNOWN_CLIENT


def add_rate_limiting(app: FastAPI, options: RateLimitOptions | None = None) -> None:
    options = options or RateLimitOptions()
    if not options.enabled:
        return
    limiter = FixedWindowRateLimiter(
        limit=options.limit,
        period_seconds=options.period_ms / 1000,
        queue_limit=options.queue_limit,
    )
    app.add_middleware(
        RateLimitMiddleware, limiter=limiter, trust_forwarded_for=options.trust_forwarded_for
    )
