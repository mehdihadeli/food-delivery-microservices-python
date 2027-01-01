"""Multi-agent orchestration patterns built from plain Pydantic AI agents.

Pydantic AI has no orchestration builders, so these helpers compose ``Agent.run`` calls. Magentic
planning is not provided and raises ``UnsupportedOrchestrationError``.
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.toolsets import FunctionToolset

from platform_ai import AgentOrchestrationType, UnsupportedOrchestrationError
from platform_ai_pydantic_ai.agents import agent_as_tool

FRAMEWORK_NAME = "pydantic-ai"
DEFAULT_MAX_ROUNDS = 6

type TextAgent = Agent[Any, str]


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


def _name(agent: TextAgent, index: int) -> str:
    return agent.name or f"agent{index + 1}"


def _require_agents(agents: Sequence[TextAgent], *, minimum: int = 1) -> None:
    if len(agents) < minimum:
        message = f"At least {minimum} agent(s) required, got {len(agents)}."
        raise ValueError(message)


async def run_sequential(agents: Sequence[TextAgent], task: str) -> OrchestrationResult:
    """Run agents in order; each agent receives the previous agent's answer."""
    _require_agents(agents)
    turns: list[AgentTurn] = []
    text = task
    for index, agent in enumerate(agents):
        result = await agent.run(text, infer_name=False)
        text = result.output
        turns.append(AgentTurn(agent=_name(agent, index), text=text))
    return OrchestrationResult(output=text, turns=turns)


async def run_concurrent(
    agents: Sequence[TextAgent],
    task: str,
    *,
    aggregator: TextAgent | None = None,
) -> OrchestrationResult:
    """Run all agents on the same task at once.

    The answers are joined as ``name: text`` lines, or summarised by ``aggregator`` when given.
    """
    _require_agents(agents)
    async with asyncio.TaskGroup() as group:
        runs = [group.create_task(agent.run(task, infer_name=False)) for agent in agents]
    turns = [
        AgentTurn(agent=_name(agent, index), text=run.result().output)
        for index, (agent, run) in enumerate(zip(agents, runs, strict=True))
    ]
    combined = "\n".join(f"{turn.agent}: {turn.text}" for turn in turns)
    if aggregator is None:
        return OrchestrationResult(output=combined, turns=turns)
    summary = await aggregator.run(
        f"Task: {task}\n\nAnswers:\n{combined}",
        infer_name=False,
    )
    return OrchestrationResult(
        output=summary.output, turns=[*turns, AgentTurn("aggregator", summary.output)]
    )


async def run_handoff(
    router: TextAgent,
    specialists: Sequence[TextAgent],
    task: str,
) -> OrchestrationResult:
    """Let ``router`` delegate to the specialist that fits the task.

    Each specialist becomes a tool of the router for this run, so the router decides which to call.
    """
    _require_agents(specialists)
    toolset = FunctionToolset([agent_as_tool(specialist) for specialist in specialists])
    result = await router.run(task, toolsets=[toolset], infer_name=False)
    return OrchestrationResult(
        output=result.output,
        turns=[AgentTurn(agent=router.name or "router", text=result.output)],
    )


async def run_group_chat(
    agents: Sequence[TextAgent],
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
        result = await agents[index].run(
            f"Task: {task}\n\nConversation so far:\n{transcript}\n\nIt is your turn, {speaker}.",
            infer_name=False,
        )
        turn = AgentTurn(agent=speaker, text=result.output)
        turns.append(turn)
        if is_done is not None and is_done(turn):
            break
    return OrchestrationResult(output=turns[-1].text, turns=turns)


async def run_orchestration(
    orchestration: AgentOrchestrationType,
    agents: Sequence[TextAgent],
    task: str,
    *,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
) -> OrchestrationResult:
    """Run ``task`` with the chosen orchestration.

    For ``HANDOFF`` the first agent is the router and the rest are specialists.

    Raises:
        UnsupportedOrchestrationError: For ``MAGENTIC``.
    """
    _require_agents(agents)
    match orchestration:
        case AgentOrchestrationType.NORMAL:
            result = await agents[0].run(task, infer_name=False)
            return OrchestrationResult(
                output=result.output,
                turns=[AgentTurn(agent=_name(agents[0], 0), text=result.output)],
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
            raise UnsupportedOrchestrationError(
                framework=FRAMEWORK_NAME,
                orchestration=orchestration,
            )
