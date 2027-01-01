"""FastAPI endpoints: ``/health`` (readiness), ``/alive`` (liveness) and the detailed report."""

from collections import defaultdict
from urllib.parse import urlparse

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse

from platform_health_check.models import HealthReport, HealthStatus
from platform_health_check.options import HealthCheckOptions
from platform_health_check.service import HealthCheckService, ReportCache


def parse_ui_urls(ui_urls: str | None) -> dict[str, frozenset[str]]:
    """Maps each path to its allowed hosts, e.g. ``localhost:1/healthz;hub:1/healthz``."""
    hosts_by_path: defaultdict[str, set[str]] = defaultdict(set)
    for raw in (ui_urls or "").split(";"):
        url = raw.strip()
        if not url:
            continue
        parsed = urlparse(url if "://" in url else f"//{url}")
        hosts_by_path[parsed.path or "/"].add(parsed.netloc.lower())
    return {path: frozenset(hosts) for path, hosts in hosts_by_path.items()}


def report_to_json(report: HealthReport) -> dict[str, object]:
    """Same shape as the .NET HealthChecks UI response writer."""
    return {
        "status": report.status.label,
        "totalDuration": report.total_duration_seconds,
        "entries": {
            entry.name: {
                "data": entry.data,
                "description": entry.description,
                "duration": entry.duration_seconds,
                "status": entry.status.label,
                "tags": sorted(entry.tags),
            }
            for entry in report.entries
        },
    }


def _status_code(report: HealthReport) -> int:
    if report.status is HealthStatus.UNHEALTHY:
        return status.HTTP_503_SERVICE_UNAVAILABLE
    return status.HTTP_200_OK


def create_health_router(
    service: HealthCheckService, options: HealthCheckOptions | None = None
) -> APIRouter:
    options = options or HealthCheckOptions()
    cache = ReportCache(service, options.expire_after_seconds)
    router = APIRouter(tags=["Health"])

    async def readiness() -> Response:
        report = await cache.get()
        return PlainTextResponse(report.status.label, status_code=_status_code(report))

    async def liveness() -> Response:
        report = await cache.get(tag=options.live_tag)
        return PlainTextResponse(report.status.label, status_code=_status_code(report))

    router.add_api_route(
        options.health_path,
        readiness,
        summary="All checks must pass before the app receives traffic",
        response_class=PlainTextResponse,
    )
    router.add_api_route(
        options.alive_path,
        liveness,
        summary="Only checks tagged live must pass for the app to be considered alive",
        response_class=PlainTextResponse,
    )

    for path, hosts in parse_ui_urls(options.ui_urls).items():
        router.add_api_route(
            path,
            _detailed_endpoint(cache, hosts),
            summary="Detailed report, only served to the configured hosts",
            include_in_schema=False,
        )
    return router


def _detailed_endpoint(cache: ReportCache, hosts: frozenset[str]):  # noqa: ANN202
    async def detailed(request: Request) -> JSONResponse:
        # The report names dependencies, so it is hidden from any other Host header.
        if request.headers.get("host", "").lower() not in hosts:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
        report = await cache.get()
        return JSONResponse(report_to_json(report), status_code=_status_code(report))

    return detailed


def map_default_health_checks(
    app: FastAPI, service: HealthCheckService, options: HealthCheckOptions | None = None
) -> None:
    """Adds the health endpoints to ``app``."""
    app.include_router(create_health_router(service, options))
