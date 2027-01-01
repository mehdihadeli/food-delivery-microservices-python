"""Dishka provider for the framework-neutral AI services."""

from dishka import Provider, Scope, provide

from platform_ai.mcp import McpClientOptions, McpClientRegistry
from platform_ai.options import AIOptions
from platform_ai.registry import AgentRegistry


class AIProvider(Provider):
    """Registers AI options, the agent registry and the MCP client registry."""

    def __init__(
        self,
        options: AIOptions | None = None,
        mcp_options: McpClientOptions | None = None,
    ) -> None:
        super().__init__()
        self._options = options or AIOptions()
        self._mcp_options = mcp_options or McpClientOptions()

    @provide(scope=Scope.APP)
    def options(self) -> AIOptions:
        return self._options

    @provide(scope=Scope.APP)
    def mcp_options(self) -> McpClientOptions:
        return self._mcp_options

    @provide(scope=Scope.APP)
    def agent_registry(self) -> AgentRegistry:
        return AgentRegistry()

    @provide(scope=Scope.APP)
    def mcp_clients(self, options: McpClientOptions) -> McpClientRegistry:
        return McpClientRegistry.from_options(options)
