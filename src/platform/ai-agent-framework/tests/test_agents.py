"""Tests for agent construction, agent-as-tool, MCP tools and remote A2A agents."""

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from agent_framework import FunctionTool, MCPStdioTool, MCPStreamableHTTPTool
from agent_framework.a2a import A2AAgent
from fastapi import FastAPI

from platform_ai import (
    A2AAgentSpec,
    AIConfigurationError,
    AIOptions,
    McpClientRegistry,
    McpServerSpec,
    McpTransport,
    build_agent_card,
)
from platform_ai_agent_framework import (
    LOCAL_AGENT_TOOL_SUFFIX,
    REMOTE_AGENT_TOOL_SUFFIX,
    agent_as_tool,
    build_agent,
    create_mcp_tool,
    create_mcp_tools,
    create_remote_agent,
    map_agent_a2a,
    remote_agent_as_tool,
    remote_card_as_tool,
)


@pytest.fixture
async def remote_client(echo_client: Any) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client wired to an in-process app that hosts an echo agent over A2A."""
    card = build_agent_card(name="echo", description="Echoes the task", url="http://test/echo")
    app = FastAPI()
    agent = build_agent(AIOptions(), name="echo", instructions="Echo", client=echo_client)
    map_agent_a2a(app, agent=agent, agent_path="/echo", card=card)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def mcp_registry() -> McpClientRegistry:
    return McpClientRegistry(
        {
            "catalog": McpServerSpec(
                transport=McpTransport.HTTP,
                url="http://catalog/mcp",
                headers={"Authorization": "Bearer token"},
            ),
            "files": McpServerSpec(
                transport=McpTransport.STDIO, command="files-server", args=["--root", "/data"]
            ),
        }
    )


async def should_answer_with_model_text_when_running_built_agent(
    text_client: Callable[[str], Any],
) -> None:
    agent = build_agent(AIOptions(), name="helper", instructions="Help", client=text_client("done"))

    assert agent.name == "helper"
    assert (await agent.run("task")).text == "done"


def should_use_configured_chat_client_when_no_client_is_passed(ollama_options: AIOptions) -> None:
    agent = build_agent(
        ollama_options, name="helper", instructions="Help", description="Helps people"
    )

    assert agent.name == "helper"
    assert agent.description == "Helps people"


def should_name_tool_after_agent_when_exposing_agent_as_tool(echo_client: Any) -> None:
    agent = build_agent(AIOptions(), name="catalog", instructions="x", client=echo_client)

    tool = agent_as_tool(agent)

    assert tool.name == f"catalog{LOCAL_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Delegates a task to catalog."


def should_prefer_explicit_name_and_description_when_exposing_agent_as_tool(
    echo_client: Any,
) -> None:
    agent = build_agent(AIOptions(), name="catalog", instructions="x", client=echo_client)

    tool = agent_as_tool(agent, name="alias", description="Looks things up")

    assert tool.name == f"alias{LOCAL_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Looks things up"


def should_use_agent_description_when_exposing_agent_as_tool(echo_client: Any) -> None:
    agent = build_agent(
        AIOptions(), name="catalog", instructions="x", description="Finds items", client=echo_client
    )

    assert agent_as_tool(agent).description == "Finds items"


def should_reject_unnamed_agent_when_exposing_it_as_tool(echo_client: Any) -> None:
    agent = build_agent(AIOptions(), name="x", instructions="x", client=echo_client)
    agent.name = None

    with pytest.raises(ValueError, match="needs a name"):
        agent_as_tool(agent)


async def should_call_sub_agent_when_parent_uses_agent_tool(
    echo_client: Any,
    tool_calling_client: Callable[..., Any],
) -> None:
    sub_agent = build_agent(AIOptions(), name="worker", instructions="Work", client=echo_client)
    tool = agent_as_tool(sub_agent)
    parent = build_agent(
        AIOptions(),
        name="parent",
        instructions="Delegate",
        client=tool_calling_client(tool.name, task="ping"),
        tools=[tool],
    )

    assert (await parent.run("delegate")).text == "tool said: echo: ping"


def should_create_http_tool_with_headers_when_transport_is_http(
    mcp_registry: McpClientRegistry,
) -> None:
    tool = create_mcp_tool("catalog", mcp_registry.spec("catalog"))

    assert isinstance(tool, MCPStreamableHTTPTool)
    assert tool.name == "catalog"
    assert tool.url == "http://catalog/mcp"


def should_create_stdio_tool_when_transport_is_stdio(mcp_registry: McpClientRegistry) -> None:
    tool = create_mcp_tool("files", mcp_registry.spec("files"))

    assert isinstance(tool, MCPStdioTool)
    assert tool.command == "files-server"
    assert tool.args == ["--root", "/data"]


def should_reject_sse_transport_when_creating_mcp_tool() -> None:
    spec = McpServerSpec(transport=McpTransport.SSE, url="http://legacy/sse")

    with pytest.raises(AIConfigurationError, match="SSE"):
        create_mcp_tool("legacy", spec)


def should_create_one_tool_per_server_when_no_names_are_given(
    mcp_registry: McpClientRegistry,
) -> None:
    tools = create_mcp_tools(mcp_registry)

    assert [tool.name for tool in tools] == ["catalog", "files"]


def should_only_create_tools_of_named_servers_when_names_are_given(
    mcp_registry: McpClientRegistry,
) -> None:
    tools = create_mcp_tools(mcp_registry, ["files"])

    assert [tool.name for tool in tools] == ["files"]


def should_fail_when_server_name_is_unknown_while_creating_tools(
    mcp_registry: McpClientRegistry,
) -> None:
    with pytest.raises(KeyError):
        create_mcp_tools(mcp_registry, ["missing"])


def should_let_agent_own_mcp_tools_when_tools_are_passed(
    echo_client: Any, mcp_registry: McpClientRegistry
) -> None:
    agent = build_agent(
        AIOptions(),
        name="mcp-user",
        instructions="x",
        client=echo_client,
        tools=create_mcp_tools(mcp_registry),
    )

    assert agent.name == "mcp-user"


async def should_resolve_card_and_call_remote_agent_when_it_is_used_as_tool(
    remote_client: httpx.AsyncClient,
    tool_calling_client: Callable[..., Any],
) -> None:
    spec = A2AAgentSpec(name="echo", host_url="http://test", agent_path="/echo")

    tool = await remote_agent_as_tool(spec, http_client=remote_client)
    parent = build_agent(
        AIOptions(),
        name="parent",
        instructions="Delegate",
        client=tool_calling_client(tool.name, task="ping"),
        tools=[tool],
    )

    assert isinstance(tool, FunctionTool)
    assert tool.name == f"echo{REMOTE_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Echoes the task"
    assert (await parent.run("delegate")).text == "tool said: echo: ping"


def should_use_card_description_when_card_is_exposed_as_tool(
    remote_client: httpx.AsyncClient,
) -> None:
    card = build_agent_card(name="echo", description="Echoes the task", url="http://test/echo")

    tool = remote_card_as_tool(card, name="alias", http_client=remote_client)
    explicit = remote_card_as_tool(card, name="alias", http_client=remote_client, description="d")

    assert tool.name == f"alias{REMOTE_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Echoes the task"
    assert explicit.description == "d"


def should_create_a2a_agent_when_card_is_given(remote_client: httpx.AsyncClient) -> None:
    card = build_agent_card(name="echo", description="Echoes the task", url="http://test/echo")

    agent = create_remote_agent(card, http_client=remote_client)

    assert isinstance(agent, A2AAgent)
    assert agent.name == "echo"
