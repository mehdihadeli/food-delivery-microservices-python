"""Dishka provider for the health check service."""

from dishka import Provider, Scope, provide

from platform_health_check.options import HealthCheckOptions
from platform_health_check.service import HealthCheckService, create_default_service


class HealthCheckProvider(Provider):
    """Provides the options and a service holding the default checks."""

    def __init__(self, options: HealthCheckOptions | None = None) -> None:
        super().__init__()
        self._options = options or HealthCheckOptions()

    @provide(scope=Scope.APP)
    def options(self) -> HealthCheckOptions:
        return self._options

    @provide(scope=Scope.APP)
    def service(self, options: HealthCheckOptions) -> HealthCheckService:
        return create_default_service(options)
