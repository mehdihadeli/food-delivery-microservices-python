"""Tests for streaming an agent as neutral events."""

from collections.abc import Callable
from typing import Any

from agent_framework import tool

from platform_ai import (
    AIOptions,
    ChatMessage,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    collect_text,
)
from platform_ai_agent_framework import agent_streamer, build_agent

USER_HI = [ChatMessage(role="user", content="hi")]


async def should_stream_text_deltas_when_agent_answers(
    ollama_options: AIOptions,
    text_client: Callable[[str], Any],
) -> None:
    agent = build_agent(
        ollama_options, name="writer", instructions="x", client=text_client("one two three")
    )

    events = [event async for event in agent_streamer(agent)(USER_HI)]

    assert all(isinstance(event, TextDelta) for event in events)
    assert len(events) > 1
    assert "".join(event.text for event in events if isinstance(event, TextDelta)) == (
        "one two three"
    )


async def should_pass_conversation_when_streaming_with_history(
    ollama_options: AIOptions,
    echo_client: Any,
) -> None:
    agent = build_agent(ollama_options, name="echo", instructions="x", client=echo_client)

    text = await collect_text(
        agent_streamer(agent)(
            [
                ChatMessage(role="user", content="first"),
                ChatMessage(role="assistant", content="ok"),
                ChatMessage(role="user", content="second"),
            ]
        )
    )

    assert text == "echo: second"


async def should_emit_tool_events_when_agent_calls_a_tool(
    ollama_options: AIOptions,
    tool_calling_client: Callable[..., Any],
) -> None:
    @tool
    def search(term: str) -> str:
        """Search the catalog."""
        return f"found {term}"

    agent = build_agent(
        ollama_options,
        name="searcher",
        instructions="x",
        client=tool_calling_client("search", term="pizza"),
        tools=[search],
    )

    events = [event async for event in agent_streamer(agent)(USER_HI)]

    starts = [event for event in events if isinstance(event, ToolCallStarted)]
    finishes = [event for event in events if isinstance(event, ToolCallFinished)]
    assert [(s.call_id, s.name, s.arguments) for s in starts] == [
        ("call-1", "search", '{"term": "pizza"}')
    ]
    assert finishes == [ToolCallFinished(call_id="call-1", result="found pizza")]
    assert "".join(e.text for e in events if isinstance(e, TextDelta)) == "tool said: found pizza"
