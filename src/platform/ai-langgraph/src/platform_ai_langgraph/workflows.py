"""Workflows as LangGraph agents.

A LangGraph agent is a compiled graph with a ``messages`` state, so any graph that keeps that state
is already an agent. ``workflow_as_agent`` builds such a graph around a plain async workflow and
``orchestration_as_agent`` around an orchestration of agents. The result works wherever an agent
does: as a tool, over A2A, AG-UI and ACP, and in the registry.
"""

from collections.abc import Awaitable, Callable, Sequence
from typing import Any, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.graph import END, START, MessagesState, StateGraph

from platform_ai import AgentOrchestrationType
from platform_ai_langgraph.adapters import message_text
from platform_ai_langgraph.agents import Agent
from platform_ai_langgraph.orchestration import DEFAULT_MAX_ROUNDS, run_orchestration

type WorkflowRunner = Callable[[str], Awaitable[str]]

_NODE = "workflow"


def _task(messages: Sequence[BaseMessage]) -> str:
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return message_text(message)
    return ""


def workflow_as_agent(run: WorkflowRunner, *, name: str) -> Agent:
    """Wrap a workflow as an agent graph that answers every conversation with ``run``.

    Args:
        run: Runs the workflow for the text of the latest user message and returns its answer.
        name: Agent name, also used to name tools derived from the agent.
    """

    async def node(state: MessagesState) -> dict[str, list[BaseMessage]]:
        return {"messages": [AIMessage(content=await run(_task(state["messages"])))]}

    graph = StateGraph(cast("Any", MessagesState))
    graph.add_node(_NODE, node)
    graph.add_edge(START, _NODE)
    graph.add_edge(_NODE, END)
    return graph.compile(name=name)


def orchestration_as_agent(
    orchestration: AgentOrchestrationType,
    agents: Sequence[Agent],
    *,
    name: str,
    model: BaseChatModel | None = None,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> Agent:
    """Wrap an orchestration of agents as one agent.

    The orchestration runs for every conversation; its final answer is the agent's answer. See
    ``run_orchestration`` for how each orchestration uses the agents; ``HANDOFF`` needs ``model``
    for the supervisor.

    Raises:
        ValueError: When no agents are given, or for ``HANDOFF`` without ``model``.
    """
    if not agents:
        message = "At least 1 agent(s) required, got 0."
        raise ValueError(message)
    if orchestration is AgentOrchestrationType.HANDOFF and model is None:
        message = "A supervisor `model` is required for a handoff orchestration."
        raise ValueError(message)

    async def run(task: str) -> str:
        result = await run_orchestration(
            orchestration, agents, task, model=model, max_rounds=max_rounds
        )
        return result.output

    return workflow_as_agent(run, name=name)


__all__ = ["WorkflowRunner", "orchestration_as_agent", "workflow_as_agent"]
