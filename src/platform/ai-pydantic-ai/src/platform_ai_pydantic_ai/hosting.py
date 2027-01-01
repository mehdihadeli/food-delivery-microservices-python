"""Hosts and registers Pydantic AI agents."""

from typing import Any

from a2a.types import AgentCard
from fastapi import FastAPI
from pydantic_ai import Agent

from platform_ai import (
    A2uiSupport,
    AgentRegistry,
    AgentStreamer,
    map_a2a_agent,
    map_agui_agent,
    run_acp_agent,
)
from platform_ai_pydantic_ai.streaming import agent_streamer


def map_agent_a2a(
    app: FastAPI,
    *,
    agent: Agent[Any, str],
    agent_path: str,
    card: AgentCard,
) -> None:
    """Serve a Pydantic AI agent over A2A.

    Pydantic AI 2.x ships no A2A server, so the agent is wrapped by ``platform_ai.map_a2a_agent``.
    """

    async def run(text: str) -> str:
        return (await agent.run(text, infer_name=False)).output

    map_a2a_agent(app, agent_path=agent_path, card=card, run=run)


def _streamer(agent: Agent[Any, str], a2ui: A2uiSupport | None) -> AgentStreamer:
    streamer = agent_streamer(agent)
    return streamer if a2ui is None else a2ui.wrap(streamer)


def map_agent_agui(
    app: FastAPI,
    *,
    agent: Agent[Any, str],
    path: str,
    a2ui: A2uiSupport | None = None,
) -> None:
    """Serve a Pydantic AI agent (or workflow agent) over AG-UI at ``POST {path}``.

    With ``a2ui``, UI blocks in the answer become A2UI surfaces; give the agent
    ``a2ui.instructions(...)`` so the model writes them.
    """
    map_agui_agent(app, path=path, streamer=_streamer(agent, a2ui))


async def serve_agent_acp(
    agent: Agent[Any, str],
    *,
    name: str | None = None,
    version: str = "0.1.0",
    input_stream: Any = None,  # noqa: ANN401 - asyncio stream types differ per transport
    output_stream: Any = None,  # noqa: ANN401
) -> None:
    """Serve a Pydantic AI agent over ACP on stdio, or on the given streams.

    Raises:
        ValueError: When the agent has no name and none is given.
    """
    agent_name = name or agent.name
    if not agent_name:
        message = "An agent needs a name to be served over ACP."
        raise ValueError(message)
    await run_acp_agent(
        agent_streamer(agent),
        name=agent_name,
        version=version,
        input_stream=input_stream,
        output_stream=output_stream,
    )


def register_agent(
    registry: AgentRegistry,
    agent: Agent[Any, str],
    *,
    name: str | None = None,
    description: str | None = None,
) -> None:
    """Register an agent so it appears in discovery and can be looked up by name.

    Raises:
        ValueError: When the agent has no name and none is given, or the name is taken.
    """
    agent_name = name or agent.name
    if not agent_name:
        message = "An agent needs a name to be registered."
        raise ValueError(message)
    registry.register(
        name=agent_name,
        agent=agent,
        description=description or (str(agent.description) if agent.description else None),
    )
