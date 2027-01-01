"""Agent-to-Agent (A2A) hosting and client helpers built on ``a2a-sdk``.

The agent card is served at ``{agent_path}/.well-known/agent-card.json`` and the JSON-RPC
endpoint at ``{agent_path}``, matching the .NET building block's route layout.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Final
from urllib.parse import urljoin, urlparse

import httpx
from a2a.client import ClientConfig, create_client
from a2a.client.card_resolver import A2ACardResolver
from a2a.helpers.proto_helpers import get_stream_response_text, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    Role,
    SendMessageRequest,
)
from fastapi import FastAPI

AGENT_CARD_PATH: Final = ".well-known/agent-card.json"
JSONRPC_BINDING: Final = "JSONRPC"
A2A_PROTOCOL_VERSION: Final = "1.0"

TextRunner = Callable[[str], Awaitable[str]]


def agent_card_route(agent_path: str) -> str:
    """Return the absolute route that serves the agent card of ``agent_path``."""
    return f"/{agent_path.strip('/')}/{AGENT_CARD_PATH}"


@dataclass(frozen=True, slots=True)
class A2AAgentSpec:
    """Location of a remote A2A agent.

    Attributes:
        name: Name the agent is registered under.
        host_url: Base URL of the host, for example ``https://agents.internal``.
        agent_path: Route of the agent below the host, for example ``/catalog``.
    """

    name: str
    host_url: str
    agent_path: str

    def __post_init__(self) -> None:
        if not self.name.strip():
            message = "Agent name must not be blank."
            raise ValueError(message)
        parsed = urlparse(self.host_url)
        if not (parsed.scheme in {"http", "https"} and parsed.netloc):
            message = "Agent URI must be a valid absolute URI."
            raise ValueError(message)

    @property
    def agent_uri(self) -> str:
        """Absolute URL of the agent endpoint."""
        return urljoin(self.host_url.rstrip("/") + "/", self.agent_path.strip("/"))

    @property
    def card_path(self) -> str:
        """Route of the agent card relative to the host."""
        return agent_card_route(self.agent_path)


@dataclass(frozen=True, slots=True)
class A2ASkill:
    """A capability advertised on the agent card."""

    id: str
    name: str
    description: str
    tags: Sequence[str] = ()


def build_agent_card(  # noqa: PLR0913
    *,
    name: str,
    description: str,
    url: str,
    version: str = "1.0.0",
    skills: Sequence[A2ASkill] = (),
    streaming: bool = False,
) -> AgentCard:
    """Build a text-in/text-out agent card served over JSON-RPC."""
    return AgentCard(
        name=name,
        description=description,
        version=version,
        supported_interfaces=[
            AgentInterface(
                url=url,
                protocol_binding=JSONRPC_BINDING,
                protocol_version=A2A_PROTOCOL_VERSION,
            )
        ],
        capabilities=AgentCapabilities(streaming=streaming),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(id=s.id, name=s.name, description=s.description, tags=list(s.tags))
            for s in skills
        ],
    )


class TextAgentExecutor(AgentExecutor):
    """Runs a ``str -> str`` callable for each incoming A2A message and replies with one message."""

    def __init__(self, run: TextRunner) -> None:
        self._run = run

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Answer the user's message with the callable's output."""
        answer = await self._run(context.get_user_input())
        await event_queue.enqueue_event(
            new_text_message(
                answer,
                context_id=context.context_id,
                task_id=context.task_id,
                role=Role.ROLE_AGENT,
            )
        )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Single-message replies finish immediately, so there is nothing to cancel."""
        del context, event_queue


def map_a2a_agent(
    app: FastAPI,
    *,
    agent_path: str,
    card: AgentCard,
    run: TextRunner,
) -> None:
    """Serve ``run`` as an A2A agent on ``app``.

    Registers the agent card route and the JSON-RPC endpoint below ``agent_path``.
    """
    handler = DefaultRequestHandler(
        agent_executor=TextAgentExecutor(run),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(
            card,
            card_url=agent_card_route(agent_path),
        ),
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url=f"/{agent_path.strip('/')}"),
    )


async def resolve_agent_card(spec: A2AAgentSpec, *, http_client: httpx.AsyncClient) -> AgentCard:
    """Fetch the agent card from the remote agent's well-known endpoint."""
    resolver = A2ACardResolver(
        httpx_client=http_client,
        base_url=spec.host_url,
        agent_card_path=spec.card_path,
    )
    return await resolver.get_agent_card()


async def send_a2a_text(card: AgentCard, text: str, *, http_client: httpx.AsyncClient) -> str:
    """Send ``text`` to a remote A2A agent and return the text of its reply."""
    client = await create_client(card, client_config=ClientConfig(httpx_client=http_client))
    request = SendMessageRequest(message=new_text_message(text, role=Role.ROLE_USER))
    parts: list[str] = []
    try:
        async for event in client.send_message(request):
            chunk = get_stream_response_text(event)
            if chunk:
                parts.append(chunk)
    finally:
        await client.close()
    return "\n".join(parts)


__all__ = [
    "A2A_PROTOCOL_VERSION",
    "AGENT_CARD_PATH",
    "A2AAgentSpec",
    "A2ASkill",
    "TextAgentExecutor",
    "TextRunner",
    "agent_card_route",
    "build_agent_card",
    "map_a2a_agent",
    "resolve_agent_card",
    "send_a2a_text",
]
