from collections.abc import AsyncIterator, Sequence

from platform_ai import (
    A2uiMessages,
    A2uiSupport,
    ChatMessage,
    TextDelta,
    ToolCallStarted,
    collect_text,
)
from platform_ai.streaming import AgentStreamEvent

VALID_UI = 'Here you go <a2ui>\nroot = Column([Text("Hello")])\n</a2ui> done'
INVALID_UI = "Oops <a2ui>root = Nope(1)</a2ui> after"


def _streamer(*chunks: str, extra: AgentStreamEvent | None = None):
    async def stream(_: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        if extra is not None:
            yield extra
        for chunk in chunks:
            yield TextDelta(chunk)

    return stream


def _chunks(text: str, size: int) -> list[str]:
    return [text[index : index + size] for index in range(0, len(text), size)]


async def _run(support: A2uiSupport, *chunks: str, extra: AgentStreamEvent | None = None):
    stream = support.wrap(_streamer(*chunks, extra=extra))
    return [event async for event in stream([ChatMessage(role="user", content="ui")])]


def should_describe_a2ui_output_when_reading_prompt_snippet() -> None:
    support = A2uiSupport()

    assert "<a2ui>" in support.prompt_snippet
    assert support.instructions("You are a shop assistant.").startswith("You are a shop assistant.")
    assert support.prompt_snippet in support.instructions("base")


async def should_emit_messages_between_text_when_model_writes_ui() -> None:
    events = await _run(A2uiSupport(), *_chunks(VALID_UI, 7))

    messages = [event for event in events if isinstance(event, A2uiMessages)]
    assert messages
    first = messages[0].messages[0]
    assert first["version"] == "1.0"
    assert first["createSurface"]["surfaceId"] == "main"
    text = "".join(event.text for event in events if isinstance(event, TextDelta))
    assert text.startswith("Here you go")
    assert text.endswith("done")
    assert "<a2ui>" not in text
    assert "Column" not in text


async def should_pass_plain_text_through_when_model_writes_no_ui() -> None:
    events = await _run(A2uiSupport(), "Just ", "text.")

    assert not any(isinstance(event, A2uiMessages) for event in events)
    assert "".join(event.text for event in events if isinstance(event, TextDelta)) == "Just text."


async def should_drop_block_and_keep_text_when_ui_is_invalid() -> None:
    events = await _run(A2uiSupport(), INVALID_UI)

    assert not any(isinstance(event, A2uiMessages) for event in events)
    text = "".join(event.text for event in events if isinstance(event, TextDelta))
    assert "Oops" in text
    assert "after" in text
    assert "Nope" not in text


async def should_pass_other_events_through_when_wrapping() -> None:
    call = ToolCallStarted(call_id="c1", name="search")

    events = await _run(A2uiSupport(), "hi", extra=call)

    assert events[0] == call


async def should_collect_only_text_when_wrapped_stream_is_collected() -> None:
    stream = A2uiSupport().wrap(_streamer(*_chunks(VALID_UI, 5)))

    text = await collect_text(stream([ChatMessage(role="user", content="ui")]))

    assert text.startswith("Here you go")
    assert "Hello" not in text
