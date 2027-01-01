"""Tests for A2A hosting, agent registration and the dishka provider."""

import httpx
import pytest
from dishka import make_async_container
from fastapi import FastAPI
from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel

from platform_ai import (
    A2AAgentSpec,
    AgentRegistry,
    AIOptions,
    AIProvider,
    Embedder,
    TextGenerator,
    build_agent_card,
    resolve_agent_card,
    send_a2a_text,
)
from platform_ai_pydantic_ai import (
    PydanticAIEmbedder,
    PydanticAIProvider,
    PydanticAITextGenerator,
    map_agent_a2a,
    register_agent,
)


async def should_answer_a2a_message_when_agent_is_mapped(echo_model: FunctionModel) -> None:
    card = build_agent_card(name="echo", description="Echo", url="http://test/echo")
    app = FastAPI()
    map_agent_a2a(app, agent=Agent(echo_model), agent_path="/echo", card=card)
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resolved = await resolve_agent_card(
            A2AAgentSpec(name="echo", host_url="http://test", agent_path="/echo"),
            http_client=client,
        )
        reply = await send_a2a_text(resolved, "hello", http_client=client)

    assert resolved.name == "echo"
    assert reply == "echo: hello"


def should_register_agent_under_its_name_when_registering(echo_model: FunctionModel) -> None:
    registry = AgentRegistry()
    agent = Agent(echo_model, name="catalog", description="Catalog agent")

    register_agent(registry, agent)

    entry = registry.get("catalog")
    assert entry.agent is agent
    assert entry.description == "Catalog agent"


def should_prefer_explicit_name_and_description_when_registering(
    echo_model: FunctionModel,
) -> None:
    registry = AgentRegistry()

    register_agent(
        registry, Agent(echo_model, name="a"), name="alias", description="Explicit description"
    )

    assert registry.get("alias").description == "Explicit description"


def should_reject_unnamed_agent_when_registering(echo_model: FunctionModel) -> None:
    with pytest.raises(ValueError, match="needs a name"):
        register_agent(AgentRegistry(), Agent(echo_model))


def should_reject_duplicate_name_when_registering(echo_model: FunctionModel) -> None:
    registry = AgentRegistry()
    register_agent(registry, Agent(echo_model, name="a"))

    with pytest.raises(ValueError, match="already registered"):
        register_agent(registry, Agent(echo_model, name="a"))


async def should_provide_neutral_contracts_when_container_is_built(
    ollama_options: AIOptions,
) -> None:
    container = make_async_container(AIProvider(options=ollama_options), PydanticAIProvider())

    embedder = await container.get(Embedder)
    generator = await container.get(TextGenerator)
    model = await container.get(Model)
    await container.close()

    assert isinstance(embedder, PydanticAIEmbedder)
    assert isinstance(generator, PydanticAITextGenerator)
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "qwen3:0.6b"
