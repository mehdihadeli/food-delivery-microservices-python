"""Runs checks concurrently and caches probe results."""

import asyncio
import time
from collections.abc import Iterable
from logging import getLogger

from platform_health_check.checks import (
    DiskStorageCheck,
    DnsResolveCheck,
    HealthCheck,
    PrivateMemoryCheck,
    ResourceUtilizationCheck,
    SelfCheck,
    TcpConnectCheck,
)
from platform_health_check.models import (
    HealthCheckResult,
    HealthReport,
    HealthReportEntry,
)
from platform_health_check.options import HealthCheckOptions

logger = getLogger(__name__)


class HealthCheckService:
    """The registry of checks. A raising or slow check only makes itself unhealthy."""

    def __init__(
        self, checks: Iterable[HealthCheck] = (), *, check_timeout_seconds: float = 5
    ) -> None:
        self._checks: list[HealthCheck] = list(checks)
        self._timeout = check_timeout_seconds

    @property
    def checks(self) -> tuple[HealthCheck, ...]:
        return tuple(self._checks)

    def register(self, check: HealthCheck) -> None:
        self._checks.append(check)

    async def run(self, *, tag: str | None = None) -> HealthReport:
        """Runs every check, or only those carrying ``tag``."""
        selected = [check for check in self._checks if tag is None or tag in check.tags]
        started = time.perf_counter()
        entries = await asyncio.gather(*(self._run_one(check) for check in selected))
        return HealthReport(tuple(entries), time.perf_counter() - started)

    async def _run_one(self, check: HealthCheck) -> HealthReportEntry:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout):
                result = await check.check()
        except TimeoutError:
            logger.warning("Health check %s timed out after %ss", check.name, self._timeout)
            result = HealthCheckResult.unhealthy("Health check timed out")
        except Exception:
            logger.exception("Health check %s failed", check.name)
            result = HealthCheckResult.unhealthy("Health check failed")
        return HealthReportEntry(
            name=check.name,
            status=result.status,
            duration_seconds=time.perf_counter() - started,
            tags=check.tags,
            description=result.description,
            data=result.data,
        )


class ReportCache:
    """Reuses a probe's report for ``expire_after_seconds``, like the .NET output cache policy."""

    def __init__(self, service: HealthCheckService, expire_after_seconds: float) -> None:
        self._service = service
        self._ttl = expire_after_seconds
        self._entries: dict[str | None, tuple[float, HealthReport]] = {}
        self._lock = asyncio.Lock()

    async def get(self, *, tag: str | None = None) -> HealthReport:
        async with self._lock:
            cached = self._entries.get(tag)
            now = time.monotonic()
            if cached is not None and now - cached[0] < self._ttl:
                return cached[1]
            report = await self._service.run(tag=tag)
            self._entries[tag] = (time.monotonic(), report)
            return report


def create_default_service(options: HealthCheckOptions | None = None) -> HealthCheckService:
    """The default registrations of the .NET ``AddDefaultHealthChecks``, tagged for liveness."""
    options = options or HealthCheckOptions()
    live = (options.live_tag,)
    service = HealthCheckService(
        [
            SelfCheck(tags=live),
            DiskStorageCheck(
                options.disk_path,
                minimum_free_megabytes=options.disk_minimum_free_megabytes,
                tags=live,
            ),
            PrivateMemoryCheck(options.private_memory_limit_megabytes, tags=live),
            ResourceUtilizationCheck(
                cpu_degraded=options.cpu_degraded_percentage,
                cpu_unhealthy=options.cpu_unhealthy_percentage,
                memory_degraded=options.memory_degraded_percentage,
                memory_unhealthy=options.memory_unhealthy_percentage,
                tags=live,
            ),
        ],
        check_timeout_seconds=options.request_timeout_seconds,
    )
    for host in options.dns_hosts:
        service.register(DnsResolveCheck(host, tags=live))
    for endpoint in options.tcp_endpoints:
        host, _, port = endpoint.rpartition(":")
        service.register(TcpConnectCheck(host, int(port), tags=live))
    return service
