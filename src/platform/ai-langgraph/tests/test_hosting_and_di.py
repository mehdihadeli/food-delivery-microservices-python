"""Tests for A2A hosting, agent registration and the dishka provider."""

import httpx
import pytest
from dishka import make_async_container
from fastapi import FastAPI
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama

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
from platform_ai_langgraph import (
    LangChainEmbedder,
    LangChainProvider,
    LangChainTextGenerator,
    build_agent,
    map_agent_a2a,
    register_agent,
)


async def should_answer_a2a_message_when_agent_is_mapped(echo_model: BaseChatModel) -> None:
    card = build_agent_card(name="echo", description="Echo", url="http://test/echo")
    app = FastAPI()
    agent = build_agent(AIOptions(), name="echo", instructions="Echo", model=echo_model)
    map_agent_a2a(app, agent=agent, agent_path="/echo", card=card)
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resolved = await resolve_agent_card(
            A2AAgentSpec(name="echo", host_url="http://test", agent_path="/echo"),
            http_client=client,
        )
        reply = await send_a2a_text(resolved, "hello", http_client=client)

    assert resolved.name == "echo"
    assert reply == "echo: hello"


def should_register_agent_under_its_name_when_registering(echo_model: BaseChatModel) -> None:
    registry = AgentRegistry()
    agent = build_agent(AIOptions(), name="catalog", instructions="x", model=echo_model)

    register_agent(registry, agent, description="Catalog agent")

    entry = registry.get("catalog")
    assert entry.agent is agent
    assert entry.description == "Catalog agent"


def should_prefer_explicit_name_when_registering(echo_model: BaseChatModel) -> None:
    registry = AgentRegistry()
    agent = build_agent(AIOptions(), name="a", instructions="x", model=echo_model)

    register_agent(registry, agent, name="alias")

    assert "alias" in registry


def should_reject_unnamed_agent_when_registering(echo_model: BaseChatModel) -> None:
    from langchain.agents import create_agent  # noqa: PLC0415

    with pytest.raises(ValueError, match="needs a name"):
        register_agent(AgentRegistry(), create_agent(echo_model, []))


def should_reject_duplicate_name_when_registering(echo_model: BaseChatModel) -> None:
    registry = AgentRegistry()
    agent = build_agent(AIOptions(), name="a", instructions="x", model=echo_model)
    register_agent(registry, agent)

    with pytest.raises(ValueError, match="already"):
        register_agent(registry, agent)


async def should_provide_neutral_contracts_when_container_is_built(
    ollama_options: AIOptions,
) -> None:
    container = make_async_container(AIProvider(options=ollama_options), LangChainProvider())

    embedder = await container.get(Embedder)
    generator = await container.get(TextGenerator)
    model = await container.get(BaseChatModel)
    embeddings = await container.get(Embeddings)
    await container.close()

    assert isinstance(embedder, LangChainEmbedder)
    assert isinstance(generator, LangChainTextGenerator)
    assert isinstance(model, ChatOllama)
    assert embeddings is not None
