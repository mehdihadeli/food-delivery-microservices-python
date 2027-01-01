"""Tests for A2A hosting, agent registration and the dishka provider."""

from typing import Any

import httpx
import pytest
from agent_framework.ollama import OllamaEmbeddingClient
from dishka import make_async_container
from fastapi import FastAPI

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
from platform_ai_agent_framework import (
    AgentFrameworkEmbedder,
    AgentFrameworkProvider,
    AgentFrameworkTextGenerator,
    build_agent,
    enable_observability,
    map_agent_a2a,
    register_agent,
)


async def should_answer_a2a_message_when_agent_is_mapped(echo_client: Any) -> None:
    card = build_agent_card(name="echo", description="Echo", url="http://test/echo")
    app = FastAPI()
    agent = build_agent(AIOptions(), name="echo", instructions="Echo", client=echo_client)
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


def should_register_agent_under_its_name_when_registering(echo_client: Any) -> None:
    registry = AgentRegistry()
    agent = build_agent(AIOptions(), name="catalog", instructions="x", client=echo_client)

    register_agent(registry, agent, description="Catalog agent")

    entry = registry.get("catalog")
    assert entry.agent is agent
    assert entry.description == "Catalog agent"


def should_reject_unnamed_agent_when_registering(echo_client: Any) -> None:
    agent = build_agent(AIOptions(), name="x", instructions="x", client=echo_client)
    agent.name = None

    with pytest.raises(ValueError, match="needs a name"):
        register_agent(AgentRegistry(), agent)


def should_enable_instrumentation_without_error_when_called() -> None:
    enable_observability()


async def should_provide_neutral_services_when_container_is_built(
    ollama_options: AIOptions,
) -> None:
    container = make_async_container(AIProvider(options=ollama_options), AgentFrameworkProvider())

    embedder = await container.get(Embedder)
    generator = await container.get(TextGenerator)

    assert isinstance(embedder, AgentFrameworkEmbedder)
    assert isinstance(embedder._client, OllamaEmbeddingClient)  # noqa: SLF001
    assert isinstance(generator, AgentFrameworkTextGenerator)
    await container.close()
