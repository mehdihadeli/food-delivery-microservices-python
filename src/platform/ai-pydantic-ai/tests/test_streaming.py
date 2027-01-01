"""Tests for streaming an agent as neutral events."""

import json
from collections.abc import Callable

from pydantic_ai import Agent
from pydantic_ai.models.function import FunctionModel

from platform_ai import (
    ChatMessage,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    collect_text,
)
from platform_ai_pydantic_ai import agent_streamer

USER_HI = [ChatMessage(role="user", content="hi")]


async def should_stream_text_deltas_when_agent_answers(
    streaming_echo_model: FunctionModel,
) -> None:
    events = [event async for event in agent_streamer(Agent(streaming_echo_model))(USER_HI)]

    assert events == [TextDelta("echo: "), TextDelta("hi")]


async def should_pass_conversation_when_streaming_with_history(
    streaming_echo_model: FunctionModel,
) -> None:
    stream = agent_streamer(Agent(streaming_echo_model, instructions="be brief"))

    text = await collect_text(
        stream(
            [
                ChatMessage(role="user", content="first"),
                ChatMessage(role="assistant", content="ok"),
                ChatMessage(role="user", content="second"),
            ]
        )
    )

    assert text == "echo: second"


async def should_emit_tool_events_when_agent_calls_a_tool(
    streaming_tool_model: Callable[[str, str], FunctionModel],
) -> None:
    agent = Agent(streaming_tool_model("search", '{"term": "pizza"}'))

    @agent.tool_plain
    def search(term: str) -> str:
        return f"found {term}"

    events = [event async for event in agent_streamer(agent)(USER_HI)]

    started = events[0]
    assert isinstance(started, ToolCallStarted)
    assert (started.call_id, started.name) == ("call-1", "search")
    assert started.arguments is not None
    assert json.loads(started.arguments) == {"term": "pizza"}
    assert events[1] == ToolCallFinished(call_id="call-1", result="found pizza")
    assert "".join(e.text for e in events if isinstance(e, TextDelta)) == "tool said: found pizza"
