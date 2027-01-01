"""Web defaults and the health endpoints."""

from fastapi import FastAPI

from platform_health_check import HealthCheckOptions, HealthCheckService, map_default_health_checks
from platform_web import configure_web_defaults


def use_infrastructure(
    app: FastAPI,
    *,
    environment: str,
    health: HealthCheckService,
    health_options: HealthCheckOptions,
) -> None:
    configure_web_defaults(app, environment=environment)
    map_default_health_checks(app, health, health_options)
