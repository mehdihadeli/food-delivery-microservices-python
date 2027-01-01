"""Hosts, registers and instruments Agent Framework agents."""

from typing import Any

from a2a.types import AgentCard
from agent_framework import SupportsAgentRun
from agent_framework.observability import enable_instrumentation
from fastapi import FastAPI

from platform_ai import (
    A2uiSupport,
    AgentRegistry,
    map_a2a_agent,
    map_agui_agent,
    run_acp_agent,
)
from platform_ai_agent_framework.streaming import agent_streamer


def map_agent_a2a(
    app: FastAPI,
    *,
    agent: SupportsAgentRun,
    agent_path: str,
    card: AgentCard,
) -> None:
    """Serve an Agent Framework agent over A2A through ``platform_ai.map_a2a_agent``."""

    async def run(text: str) -> str:
        return (await agent.run(text)).text

    map_a2a_agent(app, agent_path=agent_path, card=card, run=run)


def map_agent_agui(
    app: FastAPI,
    *,
    agent: SupportsAgentRun,
    path: str,
    a2ui: A2uiSupport | None = None,
) -> None:
    """Serve an agent or workflow agent over AG-UI at ``POST {path}``.

    With ``a2ui``, UI blocks in the answer become A2UI surfaces; give the agent
    ``a2ui.instructions(...)`` so the model writes them.
    """
    streamer = agent_streamer(agent)
    map_agui_agent(app, path=path, streamer=streamer if a2ui is None else a2ui.wrap(streamer))


async def serve_agent_acp(
    agent: SupportsAgentRun,
    *,
    name: str | None = None,
    version: str = "0.1.0",
    input_stream: Any = None,  # noqa: ANN401 - asyncio stream types differ per transport
    output_stream: Any = None,  # noqa: ANN401
) -> None:
    """Serve an agent or workflow agent over ACP on stdio, or on the given streams.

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
    agent: SupportsAgentRun,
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
        description=description or agent.description,
    )


def enable_observability(*, sensitive_data: bool = False) -> None:
    """Turn on Agent Framework OpenTelemetry instrumentation.

    Args:
        sensitive_data: Also record prompts and responses. Leave off in production unless the
            telemetry backend is allowed to hold that data.
    """
    enable_instrumentation(enable_sensitive_data=sensitive_data)
