from dishka import make_async_container

from platform_health_check import HealthCheckOptions, HealthCheckProvider, HealthCheckService


async def should_provide_default_service_when_container_resolves_it() -> None:
    container = make_async_container(
        HealthCheckProvider(HealthCheckOptions(dns_hosts=["localhost"]))
    )

    service = await container.get(HealthCheckService)

    assert "dns_localhost" in [check.name for check in service.checks]
    assert await container.get(HealthCheckService) is service
    await container.close()
