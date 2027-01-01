import asyncio
from pathlib import Path

import httpx
import pytest
from fastapi_healthchecks.checks import Check, CheckResult
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import create_async_engine

from platform_health_check import (
    CallableCheck,
    DiskStorageCheck,
    DnsResolveCheck,
    ExternalCheckAdapter,
    HealthStatus,
    HttpEndpointCheck,
    PingCheck,
    PrivateMemoryCheck,
    ResourceUtilizationCheck,
    SqlAlchemyCheck,
    TcpConnectCheck,
)


class FakeExternalCheck(Check):
    def __init__(self, *, passed: bool) -> None:
        self._passed = passed

    async def __call__(self) -> CheckResult:
        details = None if self._passed else "Traceback (most recent call last): password=secret"
        return CheckResult(name="Fake", passed=self._passed, details=details)


class FakePinger:
    def __init__(self, *, answer: bool) -> None:
        self._answer = answer

    async def ping(self) -> bool:
        return self._answer


async def should_be_healthy_when_disk_has_enough_free_space() -> None:
    check = DiskStorageCheck(str(Path.cwd()), minimum_free_megabytes=0)

    result = await check.check()

    assert result.status is HealthStatus.HEALTHY
    assert "free_bytes" in result.data


async def should_be_unhealthy_when_disk_free_space_is_below_minimum() -> None:
    check = DiskStorageCheck(str(Path.cwd()), minimum_free_megabytes=10**12)

    assert (await check.check()).status is HealthStatus.UNHEALTHY


async def should_be_healthy_when_process_memory_is_below_limit() -> None:
    assert (await PrivateMemoryCheck(limit_megabytes=10**6).check()).status is HealthStatus.HEALTHY


async def should_be_unhealthy_when_process_memory_exceeds_limit() -> None:
    assert (await PrivateMemoryCheck(limit_megabytes=1).check()).status is HealthStatus.UNHEALTHY


async def should_be_healthy_when_utilization_is_below_thresholds() -> None:
    check = ResourceUtilizationCheck(
        cpu_degraded=101, cpu_unhealthy=102, memory_degraded=101, memory_unhealthy=102
    )

    result = await check.check()

    assert result.status is HealthStatus.HEALTHY
    assert set(result.data) == {"cpu_percent", "memory_percent"}


async def should_be_degraded_when_utilization_reaches_degraded_threshold() -> None:
    check = ResourceUtilizationCheck(
        cpu_degraded=0, cpu_unhealthy=102, memory_degraded=101, memory_unhealthy=102
    )

    assert (await check.check()).status is HealthStatus.DEGRADED


async def should_be_unhealthy_when_utilization_reaches_unhealthy_threshold() -> None:
    check = ResourceUtilizationCheck(
        cpu_degraded=0, cpu_unhealthy=101, memory_degraded=0, memory_unhealthy=0
    )

    assert (await check.check()).status is HealthStatus.UNHEALTHY


async def should_be_healthy_when_host_resolves() -> None:
    assert (await DnsResolveCheck("localhost").check()).status is HealthStatus.HEALTHY


async def should_be_unhealthy_when_host_does_not_resolve() -> None:
    result = await DnsResolveCheck("does-not-exist.invalid").check()

    assert result.status is HealthStatus.UNHEALTHY


async def should_be_healthy_when_tcp_port_accepts_connections() -> None:
    async def handle(_: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        result = await TcpConnectCheck("127.0.0.1", port).check()
    finally:
        server.close()
        await server.wait_closed()

    assert result.status is HealthStatus.HEALTHY


async def should_be_unhealthy_when_tcp_port_is_closed() -> None:
    server = await asyncio.start_server(lambda *_: None, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()

    assert (await TcpConnectCheck("127.0.0.1", port).check()).status is HealthStatus.UNHEALTHY


async def should_be_healthy_when_database_answers_select() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    try:
        result = await SqlAlchemyCheck(engine).check()
    finally:
        await engine.dispose()

    assert result.status is HealthStatus.HEALTHY


async def should_raise_when_database_is_unreachable(tmp_path: Path) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'missing' / 'db.sqlite'}")
    try:
        with pytest.raises(OperationalError):
            await SqlAlchemyCheck(engine).check()
    finally:
        await engine.dispose()


async def should_be_healthy_when_endpoint_returns_success() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200))
    async with httpx.AsyncClient(transport=transport) as client:
        result = await HttpEndpointCheck("http://svc/health", client=client).check()

    assert result.status is HealthStatus.HEALTHY
    assert result.data["status_code"] == 200


async def should_be_unhealthy_when_endpoint_returns_error_status() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(503))
    async with httpx.AsyncClient(transport=transport) as client:
        result = await HttpEndpointCheck("http://svc/health", client=client).check()

    assert result.status is HealthStatus.UNHEALTHY


async def should_follow_ping_answer_when_checking_a_client() -> None:
    healthy = await PingCheck(FakePinger(answer=True), "redis").check()
    unhealthy = await PingCheck(FakePinger(answer=False), "redis").check()

    assert healthy.status is HealthStatus.HEALTHY
    assert unhealthy.status is HealthStatus.UNHEALTHY


async def should_follow_probe_result_when_wrapping_a_callable() -> None:
    async def failing() -> bool:
        return False

    async def passing() -> None:
        return None

    assert (await CallableCheck("a", failing).check()).status is HealthStatus.UNHEALTHY
    assert (await CallableCheck("b", passing).check()).status is HealthStatus.HEALTHY


async def should_hide_traceback_when_external_check_fails() -> None:
    adapter = ExternalCheckAdapter(FakeExternalCheck(passed=False), name="rabbitmq")

    result = await adapter.check()

    assert result.status is HealthStatus.UNHEALTHY
    assert result.description == "rabbitmq check failed"
    assert adapter.name == "rabbitmq"


async def should_be_healthy_when_external_check_passes() -> None:
    adapter = ExternalCheckAdapter(FakeExternalCheck(passed=True))

    assert adapter.name == "FakeExternalCheck"
    assert (await adapter.check()).status is HealthStatus.HEALTHY
