"""Hosts and registers LangChain agents."""

from typing import Any

from a2a.types import AgentCard
from fastapi import FastAPI

from platform_ai import (
    A2uiSupport,
    AgentRegistry,
    map_a2a_agent,
    map_agui_agent,
    run_acp_agent,
)
from platform_ai_langgraph.agents import Agent, run_agent
from platform_ai_langgraph.streaming import agent_streamer


def map_agent_a2a(
    app: FastAPI,
    *,
    agent: Agent,
    agent_path: str,
    card: AgentCard,
) -> None:
    """Serve a LangChain agent over A2A through ``platform_ai.map_a2a_agent``."""

    async def run(text: str) -> str:
        return await run_agent(agent, text)

    map_a2a_agent(app, agent_path=agent_path, card=card, run=run)


def map_agent_agui(
    app: FastAPI,
    *,
    agent: Agent,
    path: str,
    a2ui: A2uiSupport | None = None,
) -> None:
    """Serve a LangGraph agent (or workflow agent) over AG-UI at ``POST {path}``.

    With ``a2ui``, UI blocks in the answer become A2UI surfaces; give the agent
    ``a2ui.instructions(...)`` so the model writes them.
    """
    streamer = agent_streamer(agent)
    map_agui_agent(app, path=path, streamer=streamer if a2ui is None else a2ui.wrap(streamer))


async def serve_agent_acp(
    agent: Agent,
    *,
    name: str | None = None,
    version: str = "0.1.0",
    input_stream: Any = None,  # noqa: ANN401 - asyncio stream types differ per transport
    output_stream: Any = None,  # noqa: ANN401
) -> None:
    """Serve a LangGraph agent over ACP on stdio, or on the given streams.

    Raises:
        ValueError: When the agent has no name and none is given.
    """
    agent_name = name or agent.name
    if not agent_name or agent_name == "LangGraph":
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
    agent: Agent,
    *,
    name: str | None = None,
    description: str | None = None,
) -> None:
    """Register an agent so it appears in discovery and can be looked up by name.

    Raises:
        ValueError: When the agent has no name and none is given, or the name is taken.
    """
    agent_name = name or agent.name
    if not agent_name or agent_name == "LangGraph":
        message = "An agent needs a name to be registered."
        raise ValueError(message)
    registry.register(name=agent_name, agent=agent, description=description)
