"""Multi-agent orchestration with the Agent Framework workflow builders.

Every ``run_*`` helper builds the matching workflow, runs it and returns the turns of the
participating agents. The ``build_*_workflow`` functions return the workflow itself for callers that
want to stream events or host it.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from agent_framework import Agent, Message, Workflow, WorkflowRunResult
from agent_framework.orchestrations import (
    ConcurrentBuilder,
    GroupChatBuilder,
    GroupChatState,
    HandoffBuilder,
    MagenticBuilder,
    SequentialBuilder,
)

from platform_ai import AgentOrchestrationType

FRAMEWORK_NAME = "agent-framework"
DEFAULT_MAX_ROUNDS = 6

type FrameworkAgent = Agent[Any]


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


def _require_agents(agents: Sequence[FrameworkAgent], *, minimum: int = 1) -> None:
    if len(agents) < minimum:
        message = f"At least {minimum} agent(s) required, got {len(agents)}."
        raise ValueError(message)


def _names(agents: Sequence[FrameworkAgent]) -> set[str]:
    return {agent.name for agent in agents if agent.name}


def _event_text(data: object) -> str:
    """Plain text of a workflow output: an agent response, a message or a list of messages."""
    if isinstance(data, Message):
        return data.text
    if isinstance(data, list):
        return "\n".join(_event_text(item) for item in data)
    return str(getattr(data, "text", data))


def _turns(result: WorkflowRunResult, names: set[str]) -> list[AgentTurn]:
    """Non-empty answers of the participating agents, in the order they were produced."""
    turns: list[AgentTurn] = []
    for event in result:
        if event.type not in {"output", "intermediate"} or event.executor_id not in names:
            continue
        text = _event_text(event.data)
        if text:
            turns.append(AgentTurn(agent=str(event.executor_id), text=text))
    return turns


def _last_text(result: WorkflowRunResult, turns: list[AgentTurn]) -> str:
    return turns[-1].text if turns else _event_text(result.get_outputs()[-1:]) if result else ""


def build_sequential_workflow(agents: Sequence[FrameworkAgent]) -> Workflow:
    """Chain agents so each one receives the conversation so far; every answer is reported."""
    _require_agents(agents)
    return SequentialBuilder(participants=list(agents), intermediate_output_from="all").build()


def build_concurrent_workflow(agents: Sequence[FrameworkAgent]) -> Workflow:
    """Fan the task out to all agents; the default aggregator joins the answers."""
    _require_agents(agents)
    return ConcurrentBuilder(participants=list(agents), intermediate_output_from="all").build()


def build_handoff_workflow(
    router: FrameworkAgent,
    specialists: Sequence[FrameworkAgent],
) -> Workflow:
    """Let ``router`` hand the conversation to one of the specialists.

    Every agent must be built with ``per_service_call_history=True``.
    """
    _require_agents(specialists)
    return (
        HandoffBuilder(participants=[router, *specialists])
        .with_start_agent(router)
        .add_handoff(router, list(specialists))
        .build()
    )


def build_group_chat_workflow(
    agents: Sequence[FrameworkAgent],
    *,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    is_done: Callable[[AgentTurn], bool] | None = None,
) -> Workflow:
    """Let agents take turns round-robin until ``max_rounds`` or ``is_done`` ends the chat."""
    _require_agents(agents)

    def select_next(state: GroupChatState) -> str:
        return list(state.participants)[state.current_round % len(state.participants)]

    def terminate(conversation: list[Message]) -> bool:
        last = conversation[-1]
        return (
            is_done(AgentTurn(agent=last.author_name or "", text=last.text)) if is_done else False
        )

    return GroupChatBuilder(
        participants=list(agents),
        selection_func=select_next,
        termination_condition=terminate if is_done else None,
        max_rounds=max_rounds,
        intermediate_output_from="all",
    ).build()


def build_magentic_workflow(
    agents: Sequence[FrameworkAgent],
    *,
    manager: FrameworkAgent,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> Workflow:
    """Let a ``manager`` agent plan the work and pick the next participant (Magentic-One)."""
    _require_agents(agents)
    return MagenticBuilder(
        participants=list(agents),
        manager_agent=manager,
        max_round_count=max_rounds,
    ).build()


async def run_sequential(agents: Sequence[FrameworkAgent], task: str) -> OrchestrationResult:
    """Run agents in order; each agent receives the previous agent's answer."""
    result = await build_sequential_workflow(agents).run(task)
    turns = _turns(result, _names(agents))
    return OrchestrationResult(output=_last_text(result, turns), turns=turns)


async def run_concurrent(agents: Sequence[FrameworkAgent], task: str) -> OrchestrationResult:
    """Run all agents on the same task at once; the output is the aggregated answer."""
    result = await build_concurrent_workflow(agents).run(task)
    turns = _turns(result, _names(agents))
    outputs = result.get_outputs()
    output = _event_text(outputs[-1]) if outputs else _last_text(result, turns)
    return OrchestrationResult(output=output, turns=turns)


async def run_handoff(
    router: FrameworkAgent,
    specialists: Sequence[FrameworkAgent],
    task: str,
) -> OrchestrationResult:
    """Run ``task`` through a handoff workflow until an agent answers without handing off."""
    result = await build_handoff_workflow(router, specialists).run(task)
    turns = _turns(result, _names([router, *specialists]))
    return OrchestrationResult(output=_last_text(result, turns), turns=turns)


async def run_group_chat(
    agents: Sequence[FrameworkAgent],
    task: str,
    *,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    is_done: Callable[[AgentTurn], bool] | None = None,
) -> OrchestrationResult:
    """Let agents take turns in a shared conversation; the output is the last agent's answer."""
    workflow = build_group_chat_workflow(agents, max_rounds=max_rounds, is_done=is_done)
    result = await workflow.run(task)
    turns = _turns(result, _names(agents))
    return OrchestrationResult(output=_last_text(result, turns), turns=turns)


async def run_magentic(
    agents: Sequence[FrameworkAgent],
    task: str,
    *,
    manager: FrameworkAgent,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> OrchestrationResult:
    """Run ``task`` with a Magentic manager that plans and delegates to the agents."""
    result = await build_magentic_workflow(agents, manager=manager, max_rounds=max_rounds).run(task)
    turns = _turns(result, _names(agents))
    outputs = result.get_outputs()
    output = _event_text(outputs[-1]) if outputs else _last_text(result, turns)
    return OrchestrationResult(output=output, turns=turns)


async def run_orchestration(
    orchestration: AgentOrchestrationType,
    agents: Sequence[FrameworkAgent],
    task: str,
    *,
    manager: FrameworkAgent | None = None,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> OrchestrationResult:
    """Run ``task`` with the chosen orchestration.

    For ``HANDOFF`` the first agent is the router and the rest are specialists. ``MAGENTIC`` needs
    a ``manager`` agent.

    Raises:
        ValueError: For ``MAGENTIC`` without ``manager``.
    """
    _require_agents(agents)
    match orchestration:
        case AgentOrchestrationType.NORMAL:
            response = await agents[0].run(task)
            return OrchestrationResult(
                output=response.text,
                turns=[AgentTurn(agent=agents[0].name or "agent1", text=response.text)],
            )
        case AgentOrchestrationType.SEQUENTIAL:
            return await run_sequential(agents, task)
        case AgentOrchestrationType.CONCURRENT:
            return await run_concurrent(agents, task)
        case AgentOrchestrationType.HANDOFF:
            _require_agents(agents, minimum=2)
            return await run_handoff(agents[0], agents[1:], task)
        case AgentOrchestrationType.GROUP_CHAT:
            return await run_group_chat(agents, task, max_rounds=max_rounds)
        case AgentOrchestrationType.MAGENTIC:
            if manager is None:
                message = "A `manager` agent is required for a magentic orchestration."
                raise ValueError(message)
            return await run_magentic(agents, task, manager=manager, max_rounds=max_rounds)
