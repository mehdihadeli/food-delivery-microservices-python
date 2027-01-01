"""Agent construction, agent-as-tool, MCP tools and remote A2A agents for Agent Framework."""

from collections.abc import Sequence
from typing import Any

import httpx
from a2a.types import AgentCard
from agent_framework import (
    Agent,
    BaseAgent,
    FunctionTool,
    MCPStdioTool,
    MCPStreamableHTTPTool,
    SupportsChatGetResponse,
)
from agent_framework.a2a import A2AAgent

from platform_ai import (
    A2AAgentSpec,
    AIConfigurationError,
    AIOptions,
    McpClientRegistry,
    McpServerSpec,
    McpTransport,
    resolve_agent_card,
    send_a2a_text,
)
from platform_ai_agent_framework.models import create_chat_client, create_chat_options

LOCAL_AGENT_TOOL_SUFFIX = "LocalAgentTool"
REMOTE_AGENT_TOOL_SUFFIX = "RemoteAgentTool"

type McpTool = MCPStreamableHTTPTool | MCPStdioTool


def build_agent(  # noqa: PLR0913
    options: AIOptions,
    *,
    name: str,
    instructions: str,
    description: str | None = None,
    client: SupportsChatGetResponse[Any] | None = None,
    tools: Sequence[Any] = (),
    per_service_call_history: bool = False,
) -> Agent[Any]:
    """Create an agent on the configured chat client.

    Args:
        options: AI settings; supply the chat client and the default chat options.
        name: Agent name, also used to name tools derived from the agent.
        instructions: System instructions of the agent.
        description: What the agent does; shown to agents that can call it as a tool.
        client: Chat client to use instead of the one built from ``options``.
        tools: Function tools, MCP tools or other tools the agent can call.
        per_service_call_history: Persist history after every service call. Handoff workflows
            require this on every participant.
    """
    return Agent(
        client or create_chat_client(options),
        instructions,
        name=name,
        description=description,
        tools=list(tools),
        default_options=create_chat_options(options),
        require_per_service_call_history_persistence=per_service_call_history,
    )


def agent_as_tool(
    agent: BaseAgent,
    *,
    name: str | None = None,
    description: str | None = None,
) -> FunctionTool:
    """Expose an agent as a tool another agent can call.

    Raises:
        ValueError: When the agent has no name and none is given.
    """
    agent_name = name or agent.name
    if not agent_name:
        message = "An agent needs a name to be used as a tool."
        raise ValueError(message)
    return agent.as_tool(
        name=f"{agent_name}{LOCAL_AGENT_TOOL_SUFFIX}",
        description=description or agent.description or f"Delegates a task to {agent_name}.",
    )


def create_mcp_tool(name: str, spec: McpServerSpec) -> McpTool:
    """Create an Agent Framework MCP tool for one server.

    Raises:
        AIConfigurationError: For the SSE transport, which Agent Framework does not offer.
    """
    match spec.transport:
        case McpTransport.HTTP:
            return MCPStreamableHTTPTool(
                name=name,
                url=str(spec.url),
                static_headers=spec.headers or None,
            )
        case McpTransport.STDIO:
            return MCPStdioTool(
                name=name,
                command=str(spec.command),
                args=list(spec.args),
                env=spec.env or None,
            )
        case McpTransport.SSE:
            message = (
                f"MCP server '{name}' uses SSE, which Agent Framework does not support; "
                "use the HTTP or stdio transport."
            )
            raise AIConfigurationError(message)


def create_mcp_tools(
    registry: McpClientRegistry,
    names: Sequence[str] | None = None,
) -> list[McpTool]:
    """Create tools for the named MCP servers, or for all of them when no names are given.

    The tools connect when the agent that owns them runs.
    """
    return [create_mcp_tool(name, registry.spec(name)) for name in (names or registry.names())]


def create_remote_agent(
    card: AgentCard,
    *,
    http_client: httpx.AsyncClient,
    name: str | None = None,
) -> A2AAgent:
    """Create an Agent Framework agent that talks to the remote A2A agent described by ``card``."""
    return A2AAgent(name=name or card.name, agent_card=card, http_client=http_client)


async def remote_agent_as_tool(
    spec: A2AAgentSpec,
    *,
    http_client: httpx.AsyncClient,
    description: str | None = None,
) -> FunctionTool:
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
) -> FunctionTool:
    """Expose the remote agent described by ``card`` as a tool."""

    async def ask_remote_agent(task: str) -> str:
        return await send_a2a_text(card, task, http_client=http_client)

    return FunctionTool(
        name=f"{name}{REMOTE_AGENT_TOOL_SUFFIX}",
        description=description or card.description or f"Delegates a task to {name}.",
        func=ask_remote_agent,
    )
