"""Tests for the orchestration helpers."""

from collections.abc import Callable

import pytest
from pydantic_ai import Agent
from pydantic_ai.models.function import FunctionModel

from platform_ai import AgentOrchestrationType, UnsupportedOrchestrationError
from platform_ai_pydantic_ai import (
    AgentTurn,
    run_concurrent,
    run_group_chat,
    run_handoff,
    run_orchestration,
    run_sequential,
)


@pytest.fixture
def make_agent(echo_model: FunctionModel) -> Callable[[str], Agent[None, str]]:
    def create(name: str) -> Agent[None, str]:
        return Agent(echo_model, name=name)

    return create


async def should_chain_answers_when_running_sequentially(
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    result = await run_sequential([make_agent("writer"), make_agent("editor")], "draft")

    assert result.output == "echo: echo: draft"
    assert [t.agent for t in result.turns] == ["writer", "editor"]
    assert result.turns[0].text == "echo: draft"


async def should_name_agents_by_position_when_they_have_no_name(echo_model: FunctionModel) -> None:
    result = await run_sequential([Agent(echo_model)], "x")

    assert result.turns[0].agent == "agent1"


async def should_join_answers_when_running_concurrently(
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    result = await run_concurrent([make_agent("a"), make_agent("b")], "topic")

    assert result.output == "a: echo: topic\nb: echo: topic"
    assert [t.agent for t in result.turns] == ["a", "b"]


async def should_summarise_answers_when_aggregator_is_given(
    make_agent: Callable[[str], Agent[None, str]],
    text_model: Callable[[str], FunctionModel],
) -> None:
    aggregator = Agent(text_model("summary"))

    result = await run_concurrent([make_agent("a")], "topic", aggregator=aggregator)

    assert result.output == "summary"
    assert result.turns[-1] == AgentTurn(agent="aggregator", text="summary")


async def should_delegate_to_specialist_when_router_calls_its_tool(
    text_model: Callable[[str], FunctionModel],
    tool_calling_model: Callable[[dict[str, str]], FunctionModel],
) -> None:
    router = Agent(tool_calling_model({"task": "refund order 7"}), name="router")
    billing = Agent(text_model("refunded"), name="billing")

    result = await run_handoff(router, [billing], "I want my money back")

    assert result.output == "tool said: refunded"
    assert result.turns == [AgentTurn(agent="router", text="tool said: refunded")]


async def should_alternate_speakers_when_running_group_chat(
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    result = await run_group_chat([make_agent("a"), make_agent("b")], "plan", max_rounds=3)

    assert [t.agent for t in result.turns] == ["a", "b", "a"]
    assert result.output == result.turns[-1].text


async def should_show_transcript_to_next_speaker_when_running_group_chat(
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    result = await run_group_chat([make_agent("a"), make_agent("b")], "plan", max_rounds=2)

    assert "a: echo: Task: plan" in result.turns[1].text
    assert "It is your turn, b." in result.turns[1].text


async def should_stop_early_when_group_chat_is_done(
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    result = await run_group_chat(
        [make_agent("a"), make_agent("b")],
        "plan",
        max_rounds=10,
        is_done=lambda turn: turn.agent == "b",
    )

    assert len(result.turns) == 2


@pytest.mark.parametrize(
    "orchestration",
    [
        AgentOrchestrationType.NORMAL,
        AgentOrchestrationType.SEQUENTIAL,
        AgentOrchestrationType.CONCURRENT,
        AgentOrchestrationType.GROUP_CHAT,
    ],
)
async def should_run_every_supported_orchestration_when_dispatching(
    orchestration: AgentOrchestrationType,
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    result = await run_orchestration(
        orchestration, [make_agent("a"), make_agent("b")], "go", max_rounds=2
    )

    assert result.output
    assert result.turns


async def should_use_first_agent_as_router_when_dispatching_handoff(
    text_model: Callable[[str], FunctionModel],
    tool_calling_model: Callable[[dict[str, str]], FunctionModel],
) -> None:
    router = Agent(tool_calling_model({"task": "t"}), name="router")
    specialist = Agent(text_model("done"), name="specialist")

    result = await run_orchestration(AgentOrchestrationType.HANDOFF, [router, specialist], "go")

    assert result.output == "tool said: done"


async def should_require_a_specialist_when_dispatching_handoff(
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    with pytest.raises(ValueError, match="At least 2"):
        await run_orchestration(AgentOrchestrationType.HANDOFF, [make_agent("only")], "go")


async def should_reject_magentic_when_dispatching(
    make_agent: Callable[[str], Agent[None, str]],
) -> None:
    with pytest.raises(UnsupportedOrchestrationError) as error:
        await run_orchestration(AgentOrchestrationType.MAGENTIC, [make_agent("a")], "go")

    assert error.value.framework == "pydantic-ai"
    assert error.value.orchestration is AgentOrchestrationType.MAGENTIC


@pytest.mark.parametrize(
    "orchestration",
    [AgentOrchestrationType.NORMAL, AgentOrchestrationType.SEQUENTIAL],
)
async def should_reject_empty_agent_list_when_dispatching(
    orchestration: AgentOrchestrationType,
) -> None:
    with pytest.raises(ValueError, match="At least 1"):
        await run_orchestration(orchestration, [], "go")
