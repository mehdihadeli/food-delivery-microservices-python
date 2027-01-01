from collections.abc import AsyncIterator, Sequence
from dataclasses import FrozenInstanceError

import pytest

from platform_ai import (
    ChatMessage,
    StateSnapshot,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    collect_text,
)
from platform_ai.streaming import AgentStreamEvent


async def _events(*events: AgentStreamEvent) -> AsyncIterator[AgentStreamEvent]:
    for event in events:
        yield event


async def should_join_text_deltas_when_collecting_text() -> None:
    events = _events(
        TextDelta("Hel"),
        ToolCallStarted(call_id="1", name="search"),
        ToolCallFinished(call_id="1", result="ok"),
        StateSnapshot({"step": 1}),
        TextDelta("lo"),
    )

    assert await collect_text(events) == "Hello"


async def should_return_empty_text_when_stream_has_no_deltas() -> None:
    assert await collect_text(_events()) == ""


async def should_accept_plain_async_generator_when_used_as_streamer() -> None:
    async def streamer(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        yield TextDelta(f"echo: {messages[-1].content}")

    text = await collect_text(streamer([ChatMessage(role="user", content="hi")]))

    assert text == "echo: hi"


def should_be_immutable_when_event_is_created() -> None:
    event = TextDelta("x")

    with pytest.raises(FrozenInstanceError):
        event.text = "y"  # type: ignore[misc]  # ty: ignore[invalid-assignment]
