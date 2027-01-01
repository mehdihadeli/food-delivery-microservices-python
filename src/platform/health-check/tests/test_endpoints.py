import httpx
import pytest
from fastapi import FastAPI

from platform_health_check import (
    HealthCheck,
    HealthCheckOptions,
    HealthCheckResult,
    HealthCheckService,
    map_default_health_checks,
    parse_ui_urls,
)


class StaticCheck(HealthCheck):
    def __init__(self, name: str, result: HealthCheckResult, tags: tuple[str, ...] = ()) -> None:
        super().__init__(name, tags)
        self._result = result

    async def check(self) -> HealthCheckResult:
        return self._result


def make_client(
    service: HealthCheckService, options: HealthCheckOptions | None = None
) -> httpx.AsyncClient:
    app = FastAPI()
    map_default_health_checks(app, service, options or HealthCheckOptions(expire_after_seconds=0))
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost:12345"
    )


async def should_return_healthy_text_when_all_checks_pass() -> None:
    service = HealthCheckService([StaticCheck("a", HealthCheckResult.healthy())])
    async with make_client(service) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.text == "Healthy"


async def should_return_ok_with_degraded_text_when_a_check_is_degraded() -> None:
    service = HealthCheckService([StaticCheck("a", HealthCheckResult.degraded())])
    async with make_client(service) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.text == "Degraded"


async def should_return_503_when_a_check_is_unhealthy() -> None:
    service = HealthCheckService([StaticCheck("a", HealthCheckResult.unhealthy("down"))])
    async with make_client(service) as client:
        response = await client.get("/health")

    assert response.status_code == 503
    assert response.text == "Unhealthy"


async def should_ignore_checks_without_live_tag_when_probing_liveness() -> None:
    service = HealthCheckService(
        [
            StaticCheck("self", HealthCheckResult.healthy(), ("live",)),
            StaticCheck("database", HealthCheckResult.unhealthy("down")),
        ]
    )
    async with make_client(service) as client:
        alive = await client.get("/alive")
        health = await client.get("/health")

    assert alive.status_code == 200
    assert health.status_code == 503


async def should_use_configured_paths_when_options_override_them() -> None:
    options = HealthCheckOptions(health_path="/ready", alive_path="/live", expire_after_seconds=0)
    async with make_client(HealthCheckService(), options) as client:
        ready = await client.get("/ready")
        old = await client.get("/health")

    assert ready.status_code == 200
    assert old.status_code == 404


async def should_not_serve_detailed_report_when_no_ui_url_is_configured() -> None:
    async with make_client(HealthCheckService()) as client:
        response = await client.get("/healthz")

    assert response.status_code == 404


async def should_serve_detailed_report_when_host_matches_ui_url() -> None:
    service = HealthCheckService(
        [StaticCheck("db", HealthCheckResult.healthy("fine", {"rows": 3}), ("ready",))]
    )
    options = HealthCheckOptions(ui_urls="localhost:12345/healthz", expire_after_seconds=0)
    async with make_client(service, options) as client:
        response = await client.get("/healthz")

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "Healthy"
    assert body["entries"]["db"]["data"] == {"rows": 3}
    assert body["entries"]["db"]["tags"] == ["ready"]
    assert body["entries"]["db"]["description"] == "fine"


async def should_hide_detailed_report_when_host_does_not_match() -> None:
    options = HealthCheckOptions(ui_urls="localhost:9999/healthz", expire_after_seconds=0)
    async with make_client(HealthCheckService(), options) as client:
        response = await client.get("/healthz")

    assert response.status_code == 404


def should_group_hosts_by_path_when_parsing_ui_urls() -> None:
    parsed = parse_ui_urls("localhost:12345/healthz;hub.docker.internal:12345/healthz;")

    assert parsed == {"/healthz": frozenset({"localhost:12345", "hub.docker.internal:12345"})}


def should_accept_schemes_when_parsing_ui_urls() -> None:
    assert parse_ui_urls("http://LocalHost:1/h") == {"/h": frozenset({"localhost:1"})}


def should_return_nothing_when_ui_urls_are_empty() -> None:
    assert parse_ui_urls(None) == {}
    assert parse_ui_urls(" ; ") == {}


def should_bind_options_when_environment_variables_are_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HEALTH_REQUEST_TIMEOUT_SECONDS", "2")
    monkeypatch.setenv("HEALTH_UI_URLS", "localhost:1/healthz")
    monkeypatch.setenv("HEALTH_DNS_HOSTS", '["example.org"]')

    options = HealthCheckOptions()

    assert options.request_timeout_seconds == 2
    assert options.ui_urls == "localhost:1/healthz"
    assert options.dns_hosts == ["example.org"]
