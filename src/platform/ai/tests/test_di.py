from dishka import make_async_container

from platform_ai import (
    AgentRegistry,
    AIOptions,
    AIProvider,
    McpClientOptions,
    McpClientRegistry,
    McpServerSpec,
    McpTransport,
    ModelOptions,
)


async def should_resolve_registries_and_options_when_container_is_built() -> None:
    options = AIOptions(chat=ModelOptions(model="m"))
    mcp_options = McpClientOptions(
        servers={"a": McpServerSpec(transport=McpTransport.HTTP, url="http://x/mcp")}
    )
    container = make_async_container(AIProvider(options, mcp_options))

    assert await container.get(AIOptions) is options
    assert (await container.get(McpClientRegistry)).names() == ["a"]
    registry = await container.get(AgentRegistry)
    assert await container.get(AgentRegistry) is registry

    await container.close()
