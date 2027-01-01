"""Agent construction, agent-as-tool, MCP toolsets and remote A2A agents for Pydantic AI."""

from collections.abc import Sequence
from typing import Any

import httpx
from a2a.types import AgentCard
from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.models import Model
from pydantic_ai.toolsets import AbstractToolset

from platform_ai import (
    A2AAgentSpec,
    AIOptions,
    McpClientRegistry,
    McpServerSpec,
    resolve_agent_card,
    send_a2a_text,
)
from platform_ai_pydantic_ai.models import create_chat_model, create_model_settings

LOCAL_AGENT_TOOL_SUFFIX = "LocalAgentTool"
REMOTE_AGENT_TOOL_SUFFIX = "RemoteAgentTool"


def build_agent(  # noqa: PLR0913
    options: AIOptions,
    *,
    name: str,
    instructions: str,
    description: str | None = None,
    model: Model | None = None,
    tools: Sequence[Tool[Any]] = (),
    toolsets: Sequence[AbstractToolset[Any]] = (),
) -> Agent[None, str]:
    """Create an agent on the configured chat model.

    Args:
        options: AI settings; supply the chat model and the default model settings.
        name: Agent name, also used to name tools derived from the agent.
        instructions: System instructions of the agent.
        description: What the agent does; shown to agents that can call it as a tool.
        model: Model to use instead of the one built from ``options``.
        tools: Function tools the agent can call.
        toolsets: Toolsets, such as MCP servers, the agent can call.

    Returns:
        A text-in/text-out agent.
    """
    return Agent(
        model or create_chat_model(options),
        name=name,
        description=description,
        instructions=instructions,
        model_settings=create_model_settings(options),
        tools=list(tools),
        toolsets=list(toolsets),
    )


def agent_as_tool(
    agent: Agent[Any, str],
    *,
    name: str | None = None,
    description: str | None = None,
) -> Tool[Any]:
    """Expose an agent as a tool another agent can call.

    The calling run's usage is shared with the sub-agent so usage limits cover the whole tree.

    Raises:
        ValueError: When the agent has no name and none is given.
    """
    agent_name = name or agent.name
    if not agent_name:
        message = "An agent needs a name to be used as a tool."
        raise ValueError(message)
    tool_description = description or agent.description or f"Delegates a task to {agent_name}."

    async def run_agent(ctx: RunContext[Any], task: str) -> str:
        result = await agent.run(task, deps=ctx.deps, usage=ctx.usage, infer_name=False)
        return result.output

    return Tool(
        run_agent,
        name=f"{agent_name}{LOCAL_AGENT_TOOL_SUFFIX}",
        description=str(tool_description),
        takes_ctx=True,
    )


def create_mcp_toolset(spec: McpServerSpec) -> MCPToolset[Any]:
    """Create a Pydantic AI toolset for one MCP server (HTTP, SSE or stdio)."""
    return MCPToolset(spec.create_client())


def create_mcp_toolsets(
    registry: McpClientRegistry,
    names: Sequence[str] | None = None,
) -> list[MCPToolset[Any]]:
    """Create toolsets for the named MCP servers, or for all of them when no names are given."""
    return [create_mcp_toolset(registry.spec(name)) for name in (names or registry.names())]


async def remote_agent_as_tool(
    spec: A2AAgentSpec,
    *,
    http_client: httpx.AsyncClient,
    description: str | None = None,
) -> Tool[Any]:
    """Resolve a remote A2A agent and expose it as a tool.

    Fetches the agent card once, when the tool is created.
    """
    card = await resolve_agent_card(spec, http_client=http_client)
    return remote_card_as_tool(
        card,
        name=spec.name,
        http_client=http_client,
        description=description,
    )


def remote_card_as_tool(
    card: AgentCard,
    *,
    name: str,
    http_client: httpx.AsyncClient,
    description: str | None = None,
) -> Tool[Any]:
    """Expose the remote agent described by ``card`` as a tool."""

    async def ask_remote_agent(task: str) -> str:
        return await send_a2a_text(card, task, http_client=http_client)

    return Tool(
        ask_remote_agent,
        name=f"{name}{REMOTE_AGENT_TOOL_SUFFIX}",
        description=description or card.description or f"Delegates a task to {name}.",
        takes_ctx=False,
    )
