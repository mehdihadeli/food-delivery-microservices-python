import asyncio
import sys
from collections.abc import AsyncIterator, Sequence
from typing import Any

import pytest
from acp import PROTOCOL_VERSION, RequestError, spawn_agent_process
from acp.schema import (
    AgentMessageChunk,
    EmbeddedResourceContentBlock,
    ResourceContentBlock,
    TextContentBlock,
    TextResourceContents,
    ToolCallProgress,
    ToolCallStart,
)

from platform_ai import (
    AcpStreamerAgent,
    ChatMessage,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    prompt_text,
)
from platform_ai.streaming import AgentStreamEvent


class RecordingClient:
    """Stands in for the editor side of the connection."""

    def __init__(self) -> None:
        self.updates: list[Any] = []

    async def session_update(self, session_id: str, update: Any, **kwargs: Any) -> None:
        self.updates.append(update)


def _text(text: str) -> TextContentBlock:
    return TextContentBlock(text=text, type="text")


def _connected(agent: AcpStreamerAgent) -> RecordingClient:
    client = RecordingClient()
    agent.on_connect(client)  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]
    return client


async def _echo(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
    yield TextDelta(f"turn {len(messages)}: ")
    yield TextDelta(messages[-1].content)


def should_flatten_blocks_when_building_prompt_text() -> None:
    blocks = [
        _text("explain"),
        ResourceContentBlock(name="readme", uri="file:///readme.md", type="resource_link"),
        EmbeddedResourceContentBlock(
            resource=TextResourceContents(uri="file:///a.py", text="print(1)"),
            type="resource",
        ),
    ]

    assert prompt_text(blocks) == "explain\nfile:///readme.md\nprint(1)"  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]


async def should_answer_with_protocol_version_when_initializing() -> None:
    agent = AcpStreamerAgent(_echo, name="platform-agent", version="2.0.0")

    response = await agent.initialize(protocol_version=1)

    assert response.agent_info is not None
    assert (response.agent_info.name, response.agent_info.version) == ("platform-agent", "2.0.0")


async def should_stream_message_chunks_when_prompting() -> None:
    agent = AcpStreamerAgent(_echo, name="a")
    client = _connected(agent)
    session = await agent.new_session(cwd=".")

    response = await agent.prompt(prompt=[_text("hi")], session_id=session.session_id)

    assert response.stop_reason == "end_turn"
    assert all(isinstance(update, AgentMessageChunk) for update in client.updates)
    assert [update.content.text for update in client.updates] == ["turn 1: ", "hi"]


async def should_remember_conversation_when_prompting_twice() -> None:
    agent = AcpStreamerAgent(_echo, name="a")
    client = _connected(agent)
    session = await agent.new_session(cwd=".")

    await agent.prompt(prompt=[_text("one")], session_id=session.session_id)
    client.updates.clear()
    await agent.prompt(prompt=[_text("two")], session_id=session.session_id)

    assert [update.content.text for update in client.updates] == ["turn 3: ", "two"]


async def should_keep_sessions_separate_when_two_are_open() -> None:
    agent = AcpStreamerAgent(_echo, name="a")
    client = _connected(agent)
    first = await agent.new_session(cwd=".")
    second = await agent.new_session(cwd=".")

    await agent.prompt(prompt=[_text("one")], session_id=first.session_id)
    await agent.prompt(prompt=[_text("two")], session_id=second.session_id)

    assert first.session_id != second.session_id
    assert [update.content.text for update in client.updates if update.content.text][::2] == [
        "turn 1: ",
        "turn 1: ",
    ]


async def should_report_tool_calls_when_streamer_calls_tools() -> None:
    async def streamer(_: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        yield ToolCallStarted(call_id="c1", name="search", arguments='{"q": 1}')
        yield ToolCallFinished(call_id="c1", result="found")
        yield TextDelta("done")

    agent = AcpStreamerAgent(streamer, name="a")
    client = _connected(agent)
    session = await agent.new_session(cwd=".")

    await agent.prompt(prompt=[_text("go")], session_id=session.session_id)

    started, finished, message = client.updates
    assert isinstance(started, ToolCallStart)
    assert (started.tool_call_id, started.title, started.status) == ("c1", "search", "in_progress")
    assert isinstance(finished, ToolCallProgress)
    assert (finished.status, finished.raw_output) == ("completed", "found")
    assert isinstance(message, AgentMessageChunk)


async def should_end_with_cancelled_when_prompt_is_cancelled() -> None:
    started = asyncio.Event()

    async def streamer(_: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        yield TextDelta("working")
        started.set()
        await asyncio.sleep(30)
        yield TextDelta("never")

    agent = AcpStreamerAgent(streamer, name="a")
    client = _connected(agent)
    session = await agent.new_session(cwd=".")

    prompt = asyncio.create_task(agent.prompt(prompt=[_text("go")], session_id=session.session_id))
    await started.wait()
    await agent.cancel(session_id=session.session_id)
    response = await prompt

    assert response.stop_reason == "cancelled"
    assert [update.content.text for update in client.updates] == ["working"]


async def should_reject_prompt_when_session_is_unknown() -> None:
    agent = AcpStreamerAgent(_echo, name="a")
    _connected(agent)

    with pytest.raises(RequestError):
        await agent.prompt(prompt=[_text("hi")], session_id="missing")


async def should_ignore_cancel_when_nothing_is_running() -> None:
    agent = AcpStreamerAgent(_echo, name="a")

    await agent.cancel(session_id="missing")


async def should_fail_when_prompting_before_connecting() -> None:
    agent = AcpStreamerAgent(_echo, name="a")
    session = await agent.new_session(cwd=".")

    with pytest.raises(RuntimeError, match="not connected"):
        await agent.prompt(prompt=[_text("hi")], session_id=session.session_id)


_STDIO_AGENT = """
import asyncio
from platform_ai import TextDelta, run_acp_agent

async def streamer(messages):
    yield TextDelta("echo: " + messages[-1].content)

asyncio.run(run_acp_agent(streamer, name="demo"))
"""


async def should_serve_prompt_over_stdio_when_running_acp_agent() -> None:
    client = RecordingClient()

    async with spawn_agent_process(client, sys.executable, "-c", _STDIO_AGENT) as (conn, _):  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]
        initialized = await conn.initialize(protocol_version=PROTOCOL_VERSION)
        session = await conn.new_session(cwd=".")
        response = await conn.prompt(prompt=[_text("hello")], session_id=session.session_id)

    assert initialized.agent_info is not None
    assert initialized.agent_info.name == "demo"
    assert response.stop_reason == "end_turn"
    assert [update.content.text for update in client.updates] == ["echo: hello"]
