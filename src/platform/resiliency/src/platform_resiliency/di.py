"""Dishka provider exposing policy options and the shared resilience pipeline."""

from dishka import Provider, Scope, provide

from platform_resiliency.options import PolicyOptions
from platform_resiliency.pipeline import ResiliencePipeline


class ResiliencyProvider(Provider):
    """One pipeline per process so circuit breaker and bulkhead state is shared."""

    def __init__(self, options: PolicyOptions | None = None) -> None:
        super().__init__()
        self._options = options or PolicyOptions()

    @provide(scope=Scope.APP)
    def options(self) -> PolicyOptions:
        return self._options

    @provide(scope=Scope.APP)
    def pipeline(self, options: PolicyOptions) -> ResiliencePipeline:
        return ResiliencePipeline(options)
