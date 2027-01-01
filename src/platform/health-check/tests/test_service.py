import asyncio
import time

from platform_health_check import (
    HealthCheck,
    HealthCheckOptions,
    HealthCheckResult,
    HealthCheckService,
    HealthStatus,
    ReportCache,
    SelfCheck,
    create_default_service,
)


class StaticCheck(HealthCheck):
    def __init__(self, name: str, result: HealthCheckResult, tags: tuple[str, ...] = ()) -> None:
        super().__init__(name, tags)
        self._result = result
        self.calls = 0

    async def check(self) -> HealthCheckResult:
        self.calls += 1
        return self._result


class RaisingCheck(HealthCheck):
    async def check(self) -> HealthCheckResult:
        message = "password=secret leaked"
        raise RuntimeError(message)


class SlowCheck(HealthCheck):
    def __init__(self, name: str, delay: float) -> None:
        super().__init__(name)
        self._delay = delay

    async def check(self) -> HealthCheckResult:
        await asyncio.sleep(self._delay)
        return HealthCheckResult.healthy()


async def should_be_healthy_when_no_checks_are_registered() -> None:
    report = await HealthCheckService().run()

    assert report.status is HealthStatus.HEALTHY
    assert report.entries == ()


async def should_report_worst_status_when_checks_disagree() -> None:
    service = HealthCheckService(
        [
            StaticCheck("a", HealthCheckResult.healthy()),
            StaticCheck("b", HealthCheckResult.degraded("slow")),
            StaticCheck("c", HealthCheckResult.unhealthy("down")),
        ]
    )

    report = await service.run()

    assert report.status is HealthStatus.UNHEALTHY
    assert {entry.name: entry.status for entry in report.entries} == {
        "a": HealthStatus.HEALTHY,
        "b": HealthStatus.DEGRADED,
        "c": HealthStatus.UNHEALTHY,
    }


async def should_report_degraded_when_no_check_is_unhealthy() -> None:
    service = HealthCheckService(
        [
            StaticCheck("a", HealthCheckResult.healthy()),
            StaticCheck("b", HealthCheckResult.degraded()),
        ]
    )

    assert (await service.run()).status is HealthStatus.DEGRADED


async def should_run_only_tagged_checks_when_tag_is_given() -> None:
    service = HealthCheckService(
        [
            StaticCheck("live", HealthCheckResult.healthy(), ("live",)),
            StaticCheck("db", HealthCheckResult.unhealthy("down")),
        ]
    )

    report = await service.run(tag="live")

    assert [entry.name for entry in report.entries] == ["live"]
    assert report.status is HealthStatus.HEALTHY


async def should_mark_check_unhealthy_without_leaking_message_when_it_raises() -> None:
    service = HealthCheckService([RaisingCheck("broken"), SelfCheck()])

    report = await service.run()

    broken = next(entry for entry in report.entries if entry.name == "broken")
    assert broken.status is HealthStatus.UNHEALTHY
    assert broken.description == "Health check failed"
    assert "secret" not in str(broken)
    assert report.status is HealthStatus.UNHEALTHY


async def should_mark_check_unhealthy_when_it_times_out() -> None:
    service = HealthCheckService([SlowCheck("slow", delay=1)], check_timeout_seconds=0.05)

    report = await service.run()

    assert report.entries[0].status is HealthStatus.UNHEALTHY
    assert report.entries[0].description == "Health check timed out"


async def should_run_checks_concurrently_when_several_are_registered() -> None:
    service = HealthCheckService([SlowCheck("a", 0.2), SlowCheck("b", 0.2)])
    started = time.perf_counter()

    await service.run()

    assert time.perf_counter() - started < 0.35


async def should_reuse_report_when_cache_has_not_expired() -> None:
    check = StaticCheck("a", HealthCheckResult.healthy())
    cache = ReportCache(HealthCheckService([check]), expire_after_seconds=60)

    first = await cache.get()
    second = await cache.get()

    assert first is second
    assert check.calls == 1


async def should_run_again_when_cache_is_disabled() -> None:
    check = StaticCheck("a", HealthCheckResult.healthy())
    cache = ReportCache(HealthCheckService([check]), expire_after_seconds=0)

    await cache.get()
    await cache.get()

    assert check.calls == 2


async def should_cache_each_tag_separately_when_reports_are_filtered() -> None:
    check = StaticCheck("a", HealthCheckResult.healthy(), ("live",))
    cache = ReportCache(HealthCheckService([check]), expire_after_seconds=60)

    await cache.get()
    await cache.get(tag="live")

    assert check.calls == 2


async def should_register_live_default_checks_when_creating_default_service() -> None:
    service = create_default_service(HealthCheckOptions())

    assert [check.name for check in service.checks] == [
        "self",
        "disk_storage",
        "private_memory",
        "resource_utilization",
    ]
    assert all("live" in check.tags for check in service.checks)


async def should_add_dns_and_tcp_checks_when_configured() -> None:
    options = HealthCheckOptions(dns_hosts=["localhost"], tcp_endpoints=["127.0.0.1:5432"])

    names = [check.name for check in create_default_service(options).checks]

    assert "dns_localhost" in names
    assert "tcp_127.0.0.1_5432" in names
