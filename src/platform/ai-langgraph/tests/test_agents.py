"""Tests for agent construction, agent-as-tool, MCP tools and remote agents."""

from collections.abc import AsyncIterator, Callable, Mapping
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from langchain_core.language_models import BaseChatModel

from platform_ai import (
    A2AAgentSpec,
    AIOptions,
    McpClientRegistry,
    McpServerSpec,
    McpToolInfo,
    McpTransport,
    build_agent_card,
)
from platform_ai_langgraph import (
    LOCAL_AGENT_TOOL_SUFFIX,
    REMOTE_AGENT_TOOL_SUFFIX,
    agent_as_tool,
    build_agent,
    create_mcp_tools,
    map_agent_a2a,
    remote_agent_as_tool,
    remote_card_as_tool,
    run_agent,
)


class _FakeMcpRegistry(McpClientRegistry):
    """Registry that serves canned tools without connecting to a server."""

    def __init__(self) -> None:
        super().__init__(
            {
                "catalog": McpServerSpec(transport=McpTransport.HTTP, url="http://catalog/mcp"),
                "orders": McpServerSpec(transport=McpTransport.HTTP, url="http://orders/mcp"),
            }
        )
        self.calls: list[tuple[str, str, Mapping[str, Any]]] = []

    async def list_tools(self, name: str) -> list[McpToolInfo]:
        self.spec(name)
        schema = {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        }
        return [
            McpToolInfo(name=f"{name}_search", description=f"Search {name}", input_schema=schema)
        ]

    async def call_tool(
        self, name: str, tool: str, arguments: Mapping[str, Any] | None = None
    ) -> str:
        self.calls.append((name, tool, dict(arguments or {})))
        return f"{tool}: {(arguments or {}).get('query')}"


@pytest.fixture
async def remote_client(echo_model: BaseChatModel) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client wired to an in-process app that hosts an echo agent over A2A."""
    card = build_agent_card(name="echo", description="Echoes the task", url="http://test/echo")
    app = FastAPI()
    agent = build_agent(AIOptions(), name="echo", instructions="Echo", model=echo_model)
    map_agent_a2a(app, agent=agent, agent_path="/echo", card=card)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def should_answer_with_model_text_when_running_built_agent(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    agent = build_agent(AIOptions(), name="helper", instructions="Help", model=text_model("done"))

    assert agent.name == "helper"
    assert await run_agent(agent, "task") == "done"


def should_use_configured_chat_model_when_no_model_is_passed(ollama_options: AIOptions) -> None:
    agent = build_agent(ollama_options, name="helper", instructions="Help")

    assert agent.name == "helper"


def should_name_tool_after_agent_when_exposing_agent_as_tool(echo_model: BaseChatModel) -> None:
    agent = build_agent(AIOptions(), name="catalog", instructions="x", model=echo_model)

    tool = agent_as_tool(agent)

    assert tool.name == f"catalog{LOCAL_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Delegates a task to catalog."


def should_prefer_explicit_name_and_description_when_exposing_agent_as_tool(
    echo_model: BaseChatModel,
) -> None:
    agent = build_agent(AIOptions(), name="catalog", instructions="x", model=echo_model)

    tool = agent_as_tool(agent, name="alias", description="Looks things up")

    assert tool.name == f"alias{LOCAL_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Looks things up"


def should_reject_unnamed_agent_when_exposing_it_as_tool(echo_model: BaseChatModel) -> None:
    from langchain.agents import create_agent  # noqa: PLC0415

    with pytest.raises(ValueError, match="needs a name"):
        agent_as_tool(create_agent(echo_model, []))


async def should_call_sub_agent_when_parent_uses_agent_tool(
    echo_model: BaseChatModel,
    tool_calling_model: Callable[..., BaseChatModel],
) -> None:
    sub_agent = build_agent(AIOptions(), name="worker", instructions="Work", model=echo_model)
    tool = agent_as_tool(sub_agent)
    parent = build_agent(
        AIOptions(),
        name="parent",
        instructions="Delegate",
        model=tool_calling_model(tool.name, {"task": "ping"}),
        tools=[tool],
    )

    assert await run_agent(parent, "delegate") == "tool said: echo: ping"


async def should_create_one_tool_per_server_tool_when_no_names_are_given() -> None:
    tools = await create_mcp_tools(_FakeMcpRegistry())

    assert [t.name for t in tools] == ["catalog_search", "orders_search"]
    assert tools[0].description == "Search catalog"


async def should_only_create_tools_of_named_servers_when_names_are_given() -> None:
    tools = await create_mcp_tools(_FakeMcpRegistry(), ["orders"])

    assert [t.name for t in tools] == ["orders_search"]


async def should_forward_call_to_registry_when_mcp_tool_is_invoked() -> None:
    registry = _FakeMcpRegistry()
    tools = await create_mcp_tools(registry, ["catalog"])

    result = await tools[0].ainvoke({"query": "shoes"})

    assert result == "catalog_search: shoes"
    assert registry.calls == [("catalog", "catalog_search", {"query": "shoes"})]


async def should_let_agent_call_mcp_tool_when_tool_is_bound(
    tool_calling_model: Callable[..., BaseChatModel],
) -> None:
    registry = _FakeMcpRegistry()
    tools = await create_mcp_tools(registry, ["catalog"])
    agent = build_agent(
        AIOptions(),
        name="shopper",
        instructions="Shop",
        model=tool_calling_model("catalog_search", {"query": "socks"}),
        tools=tools,
    )

    assert await run_agent(agent, "find socks") == "tool said: catalog_search: socks"


async def should_fail_when_server_name_is_unknown_while_creating_tools() -> None:
    with pytest.raises(KeyError):
        await create_mcp_tools(_FakeMcpRegistry(), ["missing"])


async def should_resolve_card_and_call_remote_agent_when_it_is_used_as_tool(
    remote_client: httpx.AsyncClient,
    tool_calling_model: Callable[..., BaseChatModel],
) -> None:
    spec = A2AAgentSpec(name="echo", host_url="http://test", agent_path="/echo")
    tool = await remote_agent_as_tool(spec, http_client=remote_client)
    parent = build_agent(
        AIOptions(),
        name="parent",
        instructions="Ask",
        model=tool_calling_model(tool.name, {"task": "ping"}),
        tools=[tool],
    )

    assert tool.name == f"echo{REMOTE_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Echoes the task"
    assert await run_agent(parent, "ask the remote agent") == "tool said: echo: ping"


async def should_use_card_description_when_card_is_exposed_as_tool(
    remote_client: httpx.AsyncClient,
) -> None:
    card = build_agent_card(name="echo", description="From card", url="http://test/echo")

    tool = remote_card_as_tool(card, name="echo", http_client=remote_client)
    overridden = remote_card_as_tool(
        card, name="echo", http_client=remote_client, description="Custom"
    )

    assert tool.description == "From card"
    assert overridden.description == "Custom"
