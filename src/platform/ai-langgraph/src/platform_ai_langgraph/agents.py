"""Agent construction, agent-as-tool, MCP tools and remote A2A agents for LangChain."""

from collections.abc import Sequence
from typing import Any

import httpx
from a2a.types import AgentCard
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.graph.state import CompiledStateGraph

from platform_ai import (
    A2AAgentSpec,
    AIOptions,
    McpClientRegistry,
    resolve_agent_card,
    send_a2a_text,
)
from platform_ai_langgraph.adapters import message_text
from platform_ai_langgraph.models import create_chat_model

LOCAL_AGENT_TOOL_SUFFIX = "LocalAgentTool"
REMOTE_AGENT_TOOL_SUFFIX = "RemoteAgentTool"

type Agent = CompiledStateGraph[Any, Any, Any, Any]


def build_agent(
    options: AIOptions,
    *,
    name: str,
    instructions: str,
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] = (),
) -> Agent:
    """Create a tool-calling agent on the configured chat model.

    Args:
        options: AI settings; supply the chat model.
        name: Agent name, also used to name tools and graph nodes derived from the agent.
        instructions: System prompt of the agent.
        model: Chat model to use instead of the one built from ``options``.
        tools: Tools the agent can call.
    """
    return create_agent(
        model or create_chat_model(options),
        list(tools),
        system_prompt=instructions,
        name=name,
    )


async def run_agent(agent: Agent, text: str) -> str:
    """Send ``text`` to an agent and return the text of its final message."""
    state = await agent.ainvoke({"messages": [HumanMessage(content=text)]})
    return message_text(state["messages"][-1])


def agent_as_tool(
    agent: Agent,
    *,
    name: str | None = None,
    description: str | None = None,
) -> StructuredTool:
    """Expose an agent as a tool another agent can call.

    Raises:
        ValueError: When the agent has no name and none is given.
    """
    agent_name = name or agent.name
    if not agent_name or agent_name == "LangGraph":
        message = "An agent needs a name to be used as a tool."
        raise ValueError(message)

    async def run_sub_agent(task: str) -> str:
        return await run_agent(agent, task)

    return StructuredTool.from_function(
        coroutine=run_sub_agent,
        name=f"{agent_name}{LOCAL_AGENT_TOOL_SUFFIX}",
        description=description or f"Delegates a task to {agent_name}.",
    )


async def create_mcp_tools(
    registry: McpClientRegistry,
    names: Sequence[str] | None = None,
) -> list[StructuredTool]:
    """Create one tool per tool of the named MCP servers, or of all of them when none are named.

    ``langchain-mcp-adapters`` is not used because it conflicts with the MCP 2.x client of
    ``platform-ai``. Each call opens a short-lived connection to the server.
    """
    tools: list[StructuredTool] = []
    for server in names or registry.names():
        infos = await registry.list_tools(server)
        tools.extend(
            _mcp_tool(registry, server, info.name, info.description, info.input_schema)
            for info in infos
        )
    return tools


def _mcp_tool(
    registry: McpClientRegistry,
    server: str,
    tool: str,
    description: str | None,
    input_schema: Any,  # noqa: ANN401 - JSON schema as reported by the server
) -> StructuredTool:
    async def call(**arguments: Any) -> str:  # noqa: ANN401 - arguments follow the tool's schema
        return await registry.call_tool(server, tool, arguments)

    return StructuredTool(
        name=tool,
        description=description or f"MCP tool '{tool}' of server '{server}'.",
        args_schema=dict(input_schema),
        coroutine=call,
    )


async def remote_agent_as_tool(
    spec: A2AAgentSpec,
    *,
    http_client: httpx.AsyncClient,
    description: str | None = None,
) -> StructuredTool:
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
) -> StructuredTool:
    """Expose the remote agent described by ``card`` as a tool."""

    async def ask_remote_agent(task: str) -> str:
        return await send_a2a_text(card, task, http_client=http_client)

    return StructuredTool.from_function(
        coroutine=ask_remote_agent,
        name=f"{name}{REMOTE_AGENT_TOOL_SUFFIX}",
        description=description or card.description or f"Delegates a task to {name}.",
    )
