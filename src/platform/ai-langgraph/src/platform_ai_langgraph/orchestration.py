"""Multi-agent orchestration for LangGraph agents.

Sequential and concurrent runs are LangGraph ``StateGraph`` workflows. ``HANDOFF`` uses the
``langgraph-supervisor`` supervisor and ``run_swarm`` uses ``langgraph-swarm``. Group chat is a
round-robin conversation. Magentic planning is not provided and raises
``UnsupportedOrchestrationError``.
"""

import operator
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Annotated, Any, TypedDict, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph_supervisor import create_supervisor
from langgraph_swarm import create_swarm

from platform_ai import AgentOrchestrationType, UnsupportedOrchestrationError
from platform_ai_langgraph.adapters import message_text
from platform_ai_langgraph.agents import Agent, run_agent

FRAMEWORK_NAME = "langgraph"
DEFAULT_MAX_ROUNDS = 6
_DEFAULT_NAME = "LangGraph"


@dataclass(frozen=True, slots=True)
class AgentTurn:
    """What one agent said during an orchestration."""

    agent: str
    text: str


@dataclass(frozen=True, slots=True)
class OrchestrationResult:
    """Final answer of an orchestration and the turns that led to it."""

    output: str
    turns: list[AgentTurn] = field(default_factory=list)


class _FlowState(TypedDict):
    text: str
    turns: Annotated[list[tuple[int, AgentTurn]], operator.add]


def _name(agent: Agent, index: int) -> str:
    return agent.name if agent.name and agent.name != _DEFAULT_NAME else f"agent{index + 1}"


def _require_agents(agents: Sequence[Agent], *, minimum: int = 1) -> None:
    if len(agents) < minimum:
        message = f"At least {minimum} agent(s) required, got {len(agents)}."
        raise ValueError(message)


def _ordered(turns: list[tuple[int, AgentTurn]]) -> list[AgentTurn]:
    return [turn for _, turn in sorted(turns, key=lambda item: item[0])]


def _sequential_node(agent: Agent, index: int) -> Callable[..., Any]:
    async def node(state: _FlowState) -> dict[str, Any]:
        text = await run_agent(agent, state["text"])
        return {"text": text, "turns": [(index, AgentTurn(_name(agent, index), text))]}

    return node


def _concurrent_node(agent: Agent, index: int) -> Callable[..., Any]:
    async def node(state: _FlowState) -> dict[str, Any]:
        text = await run_agent(agent, state["text"])
        return {"turns": [(index, AgentTurn(_name(agent, index), text))]}

    return node


async def run_sequential(agents: Sequence[Agent], task: str) -> OrchestrationResult:
    """Run agents in order as a LangGraph chain; each agent receives the previous answer."""
    _require_agents(agents)
    graph = StateGraph(cast("Any", _FlowState))
    node_ids = [f"agent{index + 1}" for index in range(len(agents))]
    for index, agent in enumerate(agents):
        graph.add_node(node_ids[index], _sequential_node(agent, index))
    graph.add_edge(START, node_ids[0])
    for current, following in pairwise(node_ids):
        graph.add_edge(current, following)
    graph.add_edge(node_ids[-1], END)
    state = await graph.compile().ainvoke({"text": task, "turns": []})
    return OrchestrationResult(output=state["text"], turns=_ordered(state["turns"]))


async def run_concurrent(
    agents: Sequence[Agent],
    task: str,
    *,
    aggregator: Agent | None = None,
) -> OrchestrationResult:
    """Run all agents on the same task in parallel graph branches.

    The answers are joined as ``name: text`` lines, or summarised by ``aggregator`` when given.
    """
    _require_agents(agents)
    graph = StateGraph(cast("Any", _FlowState))
    node_ids = [f"agent{index + 1}" for index in range(len(agents))]
    for index, agent in enumerate(agents):
        graph.add_node(node_ids[index], _concurrent_node(agent, index))
        graph.add_edge(START, node_ids[index])

    async def join(state: _FlowState) -> dict[str, Any]:
        combined = "\n".join(f"{turn.agent}: {turn.text}" for turn in _ordered(state["turns"]))
        if aggregator is None:
            return {"text": combined}
        summary = await run_agent(aggregator, f"Task: {task}\n\nAnswers:\n{combined}")
        return {
            "text": summary,
            "turns": [(len(agents), AgentTurn("aggregator", summary))],
        }

    graph.add_node("join", join)
    graph.add_edge(node_ids, "join")
    graph.add_edge("join", END)
    state = await graph.compile().ainvoke({"text": task, "turns": []})
    return OrchestrationResult(output=state["text"], turns=_ordered(state["turns"]))


async def run_handoff(
    model: BaseChatModel,
    agents: Sequence[Agent],
    task: str,
    *,
    prompt: str | None = None,
) -> OrchestrationResult:
    """Let a supervisor delegate to the agent that fits the task.

    Every agent needs its own name, because the supervisor selects agents through them.

    Raises:
        ValueError: When an agent has no name.
    """
    _require_agents(agents)
    if any(not agent.name or agent.name == _DEFAULT_NAME for agent in agents):
        message = "Every agent needs a name to take part in a supervised handoff."
        raise ValueError(message)
    workflow = create_supervisor(list(agents), model=model, prompt=prompt)
    state = await workflow.compile().ainvoke({"messages": [HumanMessage(content=task)]})
    output = message_text(state["messages"][-1])
    return OrchestrationResult(output=output, turns=[AgentTurn("supervisor", output)])


async def run_swarm(
    agents: Sequence[Agent],
    task: str,
    *,
    default_active_agent: str,
) -> OrchestrationResult:
    """Run a swarm where agents hand the conversation to each other with handoff tools.

    Build the agents with ``create_swarm_handoff_tool`` tools so they can pass control on.
    """
    _require_agents(agents)
    workflow = create_swarm(list(agents), default_active_agent=default_active_agent)
    state = await workflow.compile().ainvoke({"messages": [HumanMessage(content=task)]})
    output = message_text(state["messages"][-1])
    return OrchestrationResult(
        output=output,
        turns=[AgentTurn(state.get("active_agent") or default_active_agent, output)],
    )


async def run_group_chat(
    agents: Sequence[Agent],
    task: str,
    *,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    is_done: Callable[[AgentTurn], bool] | None = None,
) -> OrchestrationResult:
    """Let agents take turns in a shared conversation.

    Args:
        agents: Participants, speaking round-robin.
        task: Topic of the conversation.
        max_rounds: Total number of turns before stopping.
        is_done: Stops the chat after a turn when it returns ``True``.
    """
    _require_agents(agents)
    turns: list[AgentTurn] = []
    for round_number in range(max_rounds):
        index = round_number % len(agents)
        speaker = _name(agents[index], index)
        transcript = "\n".join(f"{turn.agent}: {turn.text}" for turn in turns) or "(nothing yet)"
        text = await run_agent(
            agents[index],
            f"Task: {task}\n\nConversation so far:\n{transcript}\n\nIt is your turn, {speaker}.",
        )
        turn = AgentTurn(agent=speaker, text=text)
        turns.append(turn)
        if is_done is not None and is_done(turn):
            break
    return OrchestrationResult(output=turns[-1].text, turns=turns)


async def run_orchestration(
    orchestration: AgentOrchestrationType,
    agents: Sequence[Agent],
    task: str,
    *,
    model: BaseChatModel | None = None,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> OrchestrationResult:
    """Run ``task`` with the chosen orchestration.

    ``HANDOFF`` needs ``model`` for the supervisor.

    Raises:
        UnsupportedOrchestrationError: For ``MAGENTIC``.
        ValueError: For ``HANDOFF`` without ``model``.
    """
    _require_agents(agents)
    match orchestration:
        case AgentOrchestrationType.NORMAL:
            text = await run_agent(agents[0], task)
            return OrchestrationResult(
                output=text, turns=[AgentTurn(agent=_name(agents[0], 0), text=text)]
            )
        case AgentOrchestrationType.SEQUENTIAL:
            return await run_sequential(agents, task)
        case AgentOrchestrationType.CONCURRENT:
            return await run_concurrent(agents, task)
        case AgentOrchestrationType.HANDOFF:
            if model is None:
                message = "A supervisor `model` is required for a handoff orchestration."
                raise ValueError(message)
            return await run_handoff(model, agents, task)
        case AgentOrchestrationType.GROUP_CHAT:
            return await run_group_chat(agents, task, max_rounds=max_rounds)
        case AgentOrchestrationType.MAGENTIC:
            raise UnsupportedOrchestrationError(
                framework=FRAMEWORK_NAME,
                orchestration=orchestration,
            )
