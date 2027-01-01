"""Tests for agent construction, agent-as-tool, MCP toolsets and remote A2A agents."""

from collections.abc import AsyncIterator, Callable

import httpx
import pytest
from fastapi import FastAPI
from pydantic_ai import Agent
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel

from platform_ai import (
    A2AAgentSpec,
    AIOptions,
    McpClientRegistry,
    McpServerSpec,
    McpTransport,
    build_agent_card,
)
from platform_ai_pydantic_ai import (
    LOCAL_AGENT_TOOL_SUFFIX,
    REMOTE_AGENT_TOOL_SUFFIX,
    agent_as_tool,
    build_agent,
    create_mcp_toolset,
    create_mcp_toolsets,
    map_agent_a2a,
    remote_agent_as_tool,
    remote_card_as_tool,
)


@pytest.fixture
async def remote_client(echo_model: FunctionModel) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client wired to an in-process app that hosts an echo agent over A2A."""
    card = build_agent_card(name="echo", description="Echoes the task", url="http://test/echo")
    app = FastAPI()
    map_agent_a2a(app, agent=Agent(echo_model), agent_path="/echo", card=card)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def should_apply_name_description_and_instructions_when_building_agent(
    ollama_options: AIOptions,
    text_model: Callable[[str], FunctionModel],
) -> None:
    agent = build_agent(
        ollama_options,
        name="catalog",
        description="Answers catalog questions",
        instructions="Be brief",
        model=text_model("ok"),
    )

    result = await agent.run("hi")

    assert agent.name == "catalog"
    assert agent.description == "Answers catalog questions"
    assert result.output == "ok"


def should_use_configured_chat_model_when_no_model_is_passed(ollama_options: AIOptions) -> None:
    agent = build_agent(ollama_options, name="catalog", instructions="Be brief")

    assert isinstance(agent.model, OpenAIChatModel)
    assert agent.model.model_name == "qwen3:0.6b"


def should_name_tool_after_agent_when_exposing_agent_as_tool(
    text_model: Callable[[str], FunctionModel],
) -> None:
    agent = Agent(text_model("x"), name="pricing", description="Knows prices")

    tool = agent_as_tool(agent)

    assert tool.name == f"pricing{LOCAL_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Knows prices"


def should_prefer_explicit_name_and_description_when_exposing_agent_as_tool(
    text_model: Callable[[str], FunctionModel],
) -> None:
    tool = agent_as_tool(
        Agent(text_model("x"), name="pricing"),
        name="billing",
        description="Handles billing",
    )

    assert tool.name == f"billing{LOCAL_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Handles billing"


def should_describe_delegation_when_agent_has_no_description(
    text_model: Callable[[str], FunctionModel],
) -> None:
    tool = agent_as_tool(Agent(text_model("x"), name="pricing"))

    assert tool.description == "Delegates a task to pricing."


def should_reject_unnamed_agent_when_exposing_it_as_tool(
    text_model: Callable[[str], FunctionModel],
) -> None:
    with pytest.raises(ValueError, match="needs a name"):
        agent_as_tool(Agent(text_model("x")))


async def should_call_sub_agent_and_share_usage_when_parent_uses_agent_tool(
    text_model: Callable[[str], FunctionModel],
    tool_calling_model: Callable[[dict[str, str]], FunctionModel],
) -> None:
    sub_agent = Agent(text_model("42 dollars"), name="pricing")
    parent = Agent(
        tool_calling_model({"task": "price of shoes"}),
        tools=[agent_as_tool(sub_agent)],
    )

    result = await parent.run("how much?")

    assert result.output == "tool said: 42 dollars"
    # Two parent requests plus one sub-agent request, because usage is shared.
    assert result.usage.requests == 3


def should_create_toolset_without_connecting_when_spec_uses_http() -> None:
    spec = McpServerSpec(transport=McpTransport.HTTP, url="http://catalog/mcp")

    toolset = create_mcp_toolset(spec)

    assert isinstance(toolset, MCPToolset)


def should_create_toolsets_for_selected_servers_when_names_are_given() -> None:
    registry = McpClientRegistry(
        {
            "catalog": McpServerSpec(transport=McpTransport.HTTP, url="http://catalog/mcp"),
            "orders": McpServerSpec(transport=McpTransport.SSE, url="http://orders/sse"),
        }
    )

    assert len(create_mcp_toolsets(registry)) == 2
    assert len(create_mcp_toolsets(registry, ["orders"])) == 1


def should_fail_when_server_name_is_unknown_while_creating_toolsets() -> None:
    with pytest.raises(KeyError):
        create_mcp_toolsets(McpClientRegistry(), ["missing"])


async def should_resolve_card_and_call_remote_agent_when_it_is_used_as_tool(
    remote_client: httpx.AsyncClient,
    tool_calling_model: Callable[[dict[str, str]], FunctionModel],
) -> None:
    spec = A2AAgentSpec(name="echo", host_url="http://test", agent_path="/echo")
    tool = await remote_agent_as_tool(spec, http_client=remote_client)
    parent = Agent(tool_calling_model({"task": "ping"}), tools=[tool])

    result = await parent.run("ask the remote agent")

    assert tool.name == f"echo{REMOTE_AGENT_TOOL_SUFFIX}"
    assert tool.description == "Echoes the task"
    assert result.output == "tool said: echo: ping"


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
