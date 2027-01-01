"""Tests for the multi-agent orchestrations."""

from collections.abc import Callable
from typing import Any

import pytest
from agent_framework import Workflow

from platform_ai import AgentOrchestrationType, AIOptions
from platform_ai_agent_framework import (
    AgentTurn,
    build_agent,
    build_concurrent_workflow,
    build_group_chat_workflow,
    build_handoff_workflow,
    build_magentic_workflow,
    build_sequential_workflow,
    run_concurrent,
    run_group_chat,
    run_handoff,
    run_orchestration,
    run_sequential,
)


@pytest.fixture
def make_agent() -> Callable[..., Any]:
    """Creates a named agent on a scripted client."""

    def create(name: str, client: Any, *, handoff: bool = False) -> Any:
        return build_agent(
            AIOptions(),
            name=name,
            instructions=f"You are {name}.",
            description=f"The {name} agent",
            client=client,
            per_service_call_history=handoff,
        )

    return create


async def should_pass_answers_along_when_running_sequential(
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
    echo_client: Any,
) -> None:
    agents = [make_agent("writer", text_client("draft")), make_agent("editor", echo_client)]

    result = await run_sequential(agents, "topic")

    assert [turn.agent for turn in result.turns] == ["writer", "editor"]
    assert result.turns[0].text == "draft"
    assert result.turns[1].text.startswith("echo:")
    assert result.output == result.turns[-1].text


async def should_collect_every_answer_when_running_concurrent(
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
) -> None:
    agents = [make_agent("alpha", text_client("A")), make_agent("beta", text_client("B"))]

    result = await run_concurrent(agents, "task")

    assert {turn.agent: turn.text for turn in result.turns} == {"alpha": "A", "beta": "B"}
    assert "A" in result.output
    assert "B" in result.output


async def should_stop_at_round_limit_when_running_group_chat(
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
) -> None:
    agents = [make_agent("alpha", text_client("A")), make_agent("beta", text_client("B"))]

    result = await run_group_chat(agents, "task", max_rounds=4)

    assert [turn.agent for turn in result.turns] == ["alpha", "beta", "alpha", "beta"]
    assert result.output == "B"


async def should_stop_when_termination_predicate_matches_in_group_chat(
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
) -> None:
    agents = [make_agent("alpha", text_client("A")), make_agent("beta", text_client("DONE"))]

    result = await run_group_chat(
        agents, "task", max_rounds=10, is_done=lambda turn: turn.text == "DONE"
    )

    assert [turn.agent for turn in result.turns] == ["alpha", "beta"]
    assert result.output == "DONE"


async def should_answer_from_specialist_when_router_hands_off(
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
    tool_calling_client: Callable[..., Any],
) -> None:
    router = make_agent("triage", tool_calling_client("handoff_to_billing"), handoff=True)
    billing = make_agent("billing", text_client("refund issued"), handoff=True)

    result = await run_handoff(router, [billing], "I want a refund")

    assert result.output == "refund issued"
    assert result.turns[-1] == AgentTurn(agent="billing", text="refund issued")


async def should_run_single_agent_when_orchestration_is_normal(
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
) -> None:
    result = await run_orchestration(
        AgentOrchestrationType.NORMAL, [make_agent("solo", text_client("ok"))], "task"
    )

    assert result.output == "ok"
    assert result.turns == [AgentTurn(agent="solo", text="ok")]


@pytest.mark.parametrize(
    "orchestration",
    [
        AgentOrchestrationType.SEQUENTIAL,
        AgentOrchestrationType.CONCURRENT,
        AgentOrchestrationType.GROUP_CHAT,
    ],
)
async def should_dispatch_to_matching_run_when_running_orchestration(
    orchestration: AgentOrchestrationType,
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
) -> None:
    agents = [make_agent("alpha", text_client("A")), make_agent("beta", text_client("B"))]

    result = await run_orchestration(orchestration, agents, "task", max_rounds=2)

    assert {turn.agent for turn in result.turns} == {"alpha", "beta"}


async def should_use_first_agent_as_router_when_orchestration_is_handoff(
    make_agent: Callable[..., Any],
    text_client: Callable[[str], Any],
    tool_calling_client: Callable[..., Any],
) -> None:
    agents = [
        make_agent("triage", tool_calling_client("handoff_to_billing"), handoff=True),
        make_agent("billing", text_client("refund issued"), handoff=True),
    ]

    result = await run_orchestration(AgentOrchestrationType.HANDOFF, agents, "refund")

    assert result.output == "refund issued"


async def should_require_two_agents_when_orchestration_is_handoff(
    make_agent: Callable[..., Any],
    echo_client: Any,
) -> None:
    with pytest.raises(ValueError, match="At least 2"):
        await run_orchestration(
            AgentOrchestrationType.HANDOFF, [make_agent("only", echo_client)], "task"
        )


async def should_require_manager_when_orchestration_is_magentic(
    make_agent: Callable[..., Any],
    echo_client: Any,
) -> None:
    with pytest.raises(ValueError, match="manager"):
        await run_orchestration(
            AgentOrchestrationType.MAGENTIC, [make_agent("worker", echo_client)], "task"
        )


async def should_reject_empty_agent_list_when_running_orchestration() -> None:
    with pytest.raises(ValueError, match="At least 1"):
        await run_orchestration(AgentOrchestrationType.SEQUENTIAL, [], "task")


def should_build_workflows_when_agents_are_given(
    make_agent: Callable[..., Any],
    echo_client: Any,
) -> None:
    agents = [make_agent("alpha", echo_client), make_agent("beta", echo_client)]
    handoff_agents = [
        make_agent("triage", echo_client, handoff=True),
        make_agent("billing", echo_client, handoff=True),
    ]
    manager = make_agent("manager", echo_client)

    workflows = [
        build_sequential_workflow(agents),
        build_concurrent_workflow(agents),
        build_group_chat_workflow(agents),
        build_handoff_workflow(handoff_agents[0], handoff_agents[1:]),
        build_magentic_workflow(agents, manager=manager),
    ]

    assert all(isinstance(workflow, Workflow) for workflow in workflows)
