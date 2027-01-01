"""Health checks: the base class and the built-in probes."""

import asyncio
import socket
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterable
from logging import getLogger
from typing import Protocol

import httpx
import psutil
from fastapi_healthchecks.checks import Check as ExternalCheck
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from platform_health_check.models import HealthCheckResult, HealthStatus

logger = getLogger(__name__)

BYTES_PER_MEGABYTE = 1024 * 1024


class HealthCheck(ABC):
    """A named probe. Tag a check ``live`` to include it in the liveness endpoint."""

    def __init__(self, name: str, tags: Iterable[str] = ()) -> None:
        self.name = name
        self.tags: frozenset[str] = frozenset(tags)

    @abstractmethod
    async def check(self) -> HealthCheckResult: ...


class SelfCheck(HealthCheck):
    """Always healthy: proves the process answers requests."""

    def __init__(self, name: str = "self", tags: Iterable[str] = ("live",)) -> None:
        super().__init__(name, tags)

    async def check(self) -> HealthCheckResult:
        return HealthCheckResult.healthy()


class CallableCheck(HealthCheck):
    """Wraps an async function: returns ``True``/``None`` when healthy, ``False`` otherwise."""

    def __init__(
        self,
        name: str,
        probe: Callable[[], Awaitable[bool | None]],
        tags: Iterable[str] = (),
    ) -> None:
        super().__init__(name, tags)
        self._probe = probe

    async def check(self) -> HealthCheckResult:
        outcome = await self._probe()
        if outcome is False:
            return HealthCheckResult.unhealthy(f"{self.name} probe returned false")
        return HealthCheckResult.healthy()


class DiskStorageCheck(HealthCheck):
    def __init__(
        self, path: str, *, minimum_free_megabytes: int, tags: Iterable[str] = ("live",)
    ) -> None:
        super().__init__("disk_storage", tags)
        self._path = path
        self._minimum_free_bytes = minimum_free_megabytes * BYTES_PER_MEGABYTE

    async def check(self) -> HealthCheckResult:
        usage = await asyncio.to_thread(psutil.disk_usage, self._path)
        data: dict[str, object] = {"path": self._path, "free_bytes": usage.free}
        if usage.free < self._minimum_free_bytes:
            return HealthCheckResult.unhealthy("Not enough free disk space", data)
        return HealthCheckResult.healthy(data=data)


class PrivateMemoryCheck(HealthCheck):
    """Unhealthy when this process' resident memory exceeds ``limit_megabytes``."""

    def __init__(self, limit_megabytes: int, tags: Iterable[str] = ("live",)) -> None:
        super().__init__("private_memory", tags)
        self._limit_bytes = limit_megabytes * BYTES_PER_MEGABYTE
        self._process = psutil.Process()

    async def check(self) -> HealthCheckResult:
        used = self._process.memory_info().rss
        data: dict[str, object] = {"used_bytes": used, "limit_bytes": self._limit_bytes}
        if used > self._limit_bytes:
            return HealthCheckResult.unhealthy("Process memory limit exceeded", data)
        return HealthCheckResult.healthy(data=data)


class ResourceUtilizationCheck(HealthCheck):
    """CPU and system memory usage with degraded and unhealthy thresholds (percent)."""

    def __init__(
        self,
        *,
        cpu_degraded: float = 80,
        cpu_unhealthy: float = 90,
        memory_degraded: float = 80,
        memory_unhealthy: float = 90,
        tags: Iterable[str] = ("live",),
    ) -> None:
        super().__init__("resource_utilization", tags)
        self._cpu = (cpu_degraded, cpu_unhealthy)
        self._memory = (memory_degraded, memory_unhealthy)

    async def check(self) -> HealthCheckResult:
        # interval=None is non-blocking: it measures since the previous call (0.0 on the first).
        cpu_percent = psutil.cpu_percent(interval=None)
        memory_percent = psutil.virtual_memory().percent
        data: dict[str, object] = {"cpu_percent": cpu_percent, "memory_percent": memory_percent}
        status = min(
            self._classify(cpu_percent, self._cpu), self._classify(memory_percent, self._memory)
        )
        description = None if status is HealthStatus.HEALTHY else "Resource usage is high"
        return HealthCheckResult(status, description, data)

    @staticmethod
    def _classify(value: float, thresholds: tuple[float, float]) -> HealthStatus:
        degraded, unhealthy = thresholds
        if value >= unhealthy:
            return HealthStatus.UNHEALTHY
        if value >= degraded:
            return HealthStatus.DEGRADED
        return HealthStatus.HEALTHY


class DnsResolveCheck(HealthCheck):
    def __init__(self, host: str, tags: Iterable[str] = ("live",)) -> None:
        super().__init__(f"dns_{host}", tags)
        self._host = host

    async def check(self) -> HealthCheckResult:
        try:
            await asyncio.get_running_loop().getaddrinfo(self._host, None)
        except socket.gaierror:
            logger.warning("DNS resolution failed for %s", self._host)
            return HealthCheckResult.unhealthy(f"Cannot resolve {self._host}")
        return HealthCheckResult.healthy()


class TcpConnectCheck(HealthCheck):
    """Opens a TCP connection; the portable stand-in for the ICMP ping check, which needs root."""

    def __init__(
        self, host: str, port: int, *, timeout_seconds: float = 2, tags: Iterable[str] = ("live",)
    ) -> None:
        super().__init__(f"tcp_{host}_{port}", tags)
        self._host = host
        self._port = port
        self._timeout = timeout_seconds

    async def check(self) -> HealthCheckResult:
        try:
            async with asyncio.timeout(self._timeout):
                _, writer = await asyncio.open_connection(self._host, self._port)
        except (OSError, TimeoutError):
            logger.warning("TCP connection failed for %s:%s", self._host, self._port)
            return HealthCheckResult.unhealthy(f"Cannot connect to {self._host}:{self._port}")
        writer.close()
        await writer.wait_closed()
        return HealthCheckResult.healthy()


class SqlAlchemyCheck(HealthCheck):
    """Runs ``SELECT 1`` on an async engine (PostgreSQL, SQLite...)."""

    def __init__(
        self, engine: AsyncEngine, name: str = "database", tags: Iterable[str] = ()
    ) -> None:
        super().__init__(name, tags)
        self._engine = engine

    async def check(self) -> HealthCheckResult:
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return HealthCheckResult.healthy()


class HttpEndpointCheck(HealthCheck):
    """Healthy when a GET to ``url`` returns a status below 400."""

    def __init__(
        self,
        url: str,
        name: str = "http",
        *,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 5,
        tags: Iterable[str] = (),
    ) -> None:
        super().__init__(name, tags)
        self._url = url
        self._client = client
        self._timeout = timeout_seconds

    async def check(self) -> HealthCheckResult:
        if self._client is not None:
            response = await self._client.get(self._url, timeout=self._timeout)
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.get(self._url)
        data: dict[str, object] = {"status_code": response.status_code}
        if response.is_error:
            return HealthCheckResult.unhealthy("Endpoint returned an error status", data)
        return HealthCheckResult.healthy(data=data)


class AsyncPinger(Protocol):
    """Anything with ``async ping()``, such as ``redis.asyncio.Redis``."""

    async def ping(self) -> object: ...


class PingCheck(HealthCheck):
    def __init__(self, client: AsyncPinger, name: str = "ping", tags: Iterable[str] = ()) -> None:
        super().__init__(name, tags)
        self._client = client

    async def check(self) -> HealthCheckResult:
        outcome = await self._client.ping()
        if outcome is False:
            return HealthCheckResult.unhealthy(f"{self.name} did not answer the ping")
        return HealthCheckResult.healthy()


class ExternalCheckAdapter(HealthCheck):
    """Runs a ``fastapi-healthchecks`` check (Postgres, Redis, RabbitMQ, HTTP...) as a health check.

    The library puts tracebacks in its result details. They are logged here and never returned.
    """

    def __init__(
        self, external: ExternalCheck, name: str | None = None, tags: Iterable[str] = ()
    ) -> None:
        super().__init__(name or type(external).__name__, tags)
        self._external = external

    async def check(self) -> HealthCheckResult:
        result = await self._external()
        if result.passed:
            return HealthCheckResult.healthy()
        logger.warning("Health check %s failed: %s", self.name, result.details)
        return HealthCheckResult.unhealthy(f"{self.name} check failed")
