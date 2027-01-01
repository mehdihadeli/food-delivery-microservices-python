"""Tests for the orchestration helpers."""

from collections.abc import Callable, Sequence

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from platform_ai import AgentOrchestrationType, AIOptions, UnsupportedOrchestrationError
from platform_ai_langgraph import (
    AgentTurn,
    build_agent,
    create_swarm_handoff_tool,
    run_concurrent,
    run_group_chat,
    run_handoff,
    run_orchestration,
    run_sequential,
    run_swarm,
)
from platform_ai_langgraph.agents import Agent


def _agent(name: str, model: BaseChatModel, tools: Sequence[BaseTool] = ()) -> Agent:
    return build_agent(
        AIOptions(), name=name, instructions=f"You are {name}", model=model, tools=tools
    )


async def should_pass_each_answer_to_next_agent_when_running_sequentially(
    text_model: Callable[[str], BaseChatModel], echo_model: BaseChatModel
) -> None:
    agents = [_agent("first", text_model("draft")), _agent("second", echo_model)]

    result = await run_sequential(agents, "task")

    assert result.output == "echo: draft"
    assert [t.agent for t in result.turns] == ["first", "second"]
    assert [t.text for t in result.turns] == ["draft", "echo: draft"]


async def should_name_agents_by_position_when_they_have_no_name(
    echo_model: BaseChatModel,
) -> None:
    from langchain.agents import create_agent  # noqa: PLC0415

    result = await run_sequential([create_agent(echo_model, [])], "x")

    assert result.turns[0].agent == "agent1"


async def should_reject_empty_agent_list_when_running_sequentially() -> None:
    with pytest.raises(ValueError, match="At least 1"):
        await run_sequential([], "task")


async def should_collect_every_answer_in_order_when_running_concurrently(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    agents = [_agent("a", text_model("one")), _agent("b", text_model("two"))]

    result = await run_concurrent(agents, "task")

    assert result.output == "a: one\nb: two"
    assert [t.agent for t in result.turns] == ["a", "b"]


async def should_summarise_answers_when_an_aggregator_is_given(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    agents = [_agent("a", text_model("one")), _agent("b", text_model("two"))]

    result = await run_concurrent(agents, "task", aggregator=_agent("sum", text_model("both")))

    assert result.output == "both"
    assert [t.agent for t in result.turns] == ["a", "b", "aggregator"]


async def should_speak_round_robin_until_max_rounds_when_running_group_chat(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    agents = [_agent("a", text_model("x")), _agent("b", text_model("y"))]

    result = await run_group_chat(agents, "topic", max_rounds=3)

    assert [t.agent for t in result.turns] == ["a", "b", "a"]
    assert result.output == "x"


async def should_stop_early_when_is_done_returns_true(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    agents = [_agent("a", text_model("x")), _agent("b", text_model("DONE"))]

    result = await run_group_chat(
        agents, "topic", is_done=lambda turn: turn.text == "DONE", max_rounds=10
    )

    assert [t.agent for t in result.turns] == ["a", "b"]


async def should_run_supervised_handoff_when_supervisor_delegates(
    text_model: Callable[[str], BaseChatModel],
    tool_calling_model: Callable[..., BaseChatModel],
) -> None:
    worker = _agent("worker", text_model("worked"))
    supervisor_model = tool_calling_model("transfer_to_worker", {}, final="all done")

    result = await run_handoff(supervisor_model, [worker], "do it")

    assert result.output == "all done"
    assert result.turns == [AgentTurn("supervisor", "all done")]


async def should_reject_unnamed_agent_when_running_supervised_handoff(
    echo_model: BaseChatModel,
) -> None:
    from langchain.agents import create_agent  # noqa: PLC0415

    with pytest.raises(ValueError, match="needs a name"):
        await run_handoff(echo_model, [create_agent(echo_model, [])], "x")


async def should_hand_conversation_over_when_running_swarm(
    text_model: Callable[[str], BaseChatModel],
    tool_calling_model: Callable[..., BaseChatModel],
) -> None:
    alice = _agent(
        "alice",
        tool_calling_model("transfer_to_bob", {}, final="alice finished"),
        tools=[create_swarm_handoff_tool(agent_name="bob")],
    )
    bob = _agent("bob", text_model("bob answers"))

    result = await run_swarm([alice, bob], "hi", default_active_agent="alice")

    assert result.output == "bob answers"
    assert result.turns[0].agent == "bob"


async def should_run_first_agent_when_orchestration_is_normal(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    result = await run_orchestration(
        AgentOrchestrationType.NORMAL, [_agent("a", text_model("hi"))], "task"
    )

    assert result.output == "hi"


@pytest.mark.parametrize(
    "orchestration",
    [
        AgentOrchestrationType.SEQUENTIAL,
        AgentOrchestrationType.CONCURRENT,
        AgentOrchestrationType.GROUP_CHAT,
    ],
)
async def should_dispatch_to_pattern_when_orchestration_is_chosen(
    orchestration: AgentOrchestrationType, text_model: Callable[[str], BaseChatModel]
) -> None:
    result = await run_orchestration(
        orchestration, [_agent("a", text_model("x")), _agent("b", text_model("y"))], "task"
    )

    assert result.turns


async def should_require_supervisor_model_when_orchestration_is_handoff(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    with pytest.raises(ValueError, match="supervisor"):
        await run_orchestration(
            AgentOrchestrationType.HANDOFF, [_agent("a", text_model("x"))], "task"
        )


async def should_reject_magentic_when_orchestration_is_unsupported(
    text_model: Callable[[str], BaseChatModel],
) -> None:
    with pytest.raises(UnsupportedOrchestrationError):
        await run_orchestration(
            AgentOrchestrationType.MAGENTIC, [_agent("a", text_model("x"))], "task"
        )
