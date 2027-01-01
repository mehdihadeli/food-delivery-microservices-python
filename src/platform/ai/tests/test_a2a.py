from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from platform_ai import (
    AGENT_CARD_PATH,
    A2AAgentSpec,
    A2ASkill,
    agent_card_route,
    build_agent_card,
    map_a2a_agent,
    resolve_agent_card,
    send_a2a_text,
)


async def _echo(text: str) -> str:
    return f"echo: {text}"


@pytest.fixture
async def a2a_client() -> AsyncIterator[httpx.AsyncClient]:
    card = build_agent_card(
        name="echo",
        description="Echoes text",
        url="http://test/echo",
        skills=[A2ASkill(id="echo", name="Echo", description="Repeats input", tags=("demo",))],
    )
    app = FastAPI()
    map_a2a_agent(app, agent_path="/echo", card=card, run=_echo)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def should_use_well_known_card_path_when_building_route() -> None:
    assert AGENT_CARD_PATH == ".well-known/agent-card.json"
    assert agent_card_route("/echo/") == "/echo/.well-known/agent-card.json"
    assert agent_card_route("echo") == "/echo/.well-known/agent-card.json"


def should_join_host_and_path_when_building_agent_uri() -> None:
    spec = A2AAgentSpec(name="catalog", host_url="https://agents.internal/", agent_path="/catalog")

    assert spec.agent_uri == "https://agents.internal/catalog"
    assert spec.card_path == "/catalog/.well-known/agent-card.json"


@pytest.mark.parametrize("host_url", ["", "agents.internal", "ftp://agents.internal", "http://"])
def should_reject_host_url_when_it_is_not_an_absolute_http_uri(host_url: str) -> None:
    with pytest.raises(ValueError, match="absolute URI"):
        A2AAgentSpec(name="catalog", host_url=host_url, agent_path="/catalog")


def should_reject_blank_name_when_creating_spec() -> None:
    with pytest.raises(ValueError, match="blank"):
        A2AAgentSpec(name=" ", host_url="http://x", agent_path="/a")


def should_describe_text_agent_when_building_card() -> None:
    card = build_agent_card(
        name="echo",
        description="Echoes text",
        url="http://test/echo",
        version="2.0.0",
        skills=[A2ASkill(id="s", name="S", description="d", tags=("t",))],
    )

    assert card.name == "echo"
    assert card.version == "2.0.0"
    assert card.supported_interfaces[0].url == "http://test/echo"
    assert card.supported_interfaces[0].protocol_binding == "JSONRPC"
    assert list(card.default_input_modes) == ["text/plain"]
    assert [s.id for s in card.skills] == ["s"]
    assert list(card.skills[0].tags) == ["t"]


async def should_serve_agent_card_when_requesting_well_known_path(
    a2a_client: httpx.AsyncClient,
) -> None:
    response = await a2a_client.get("/echo/.well-known/agent-card.json")

    assert response.status_code == 200
    assert response.json()["name"] == "echo"


async def should_resolve_card_when_agent_is_hosted(a2a_client: httpx.AsyncClient) -> None:
    spec = A2AAgentSpec(name="echo", host_url="http://test", agent_path="/echo")

    card = await resolve_agent_card(spec, http_client=a2a_client)

    assert card.name == "echo"
    assert card.skills[0].name == "Echo"


async def should_round_trip_text_when_sending_to_hosted_agent(
    a2a_client: httpx.AsyncClient,
) -> None:
    spec = A2AAgentSpec(name="echo", host_url="http://test", agent_path="/echo")
    card = await resolve_agent_card(spec, http_client=a2a_client)

    reply = await send_a2a_text(card, "hello", http_client=a2a_client)

    assert reply == "echo: hello"
