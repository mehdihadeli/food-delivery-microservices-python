import json
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx
import pytest
from ag_ui.core import RunAgentInput
from fastapi import FastAPI

from platform_ai import (
    A2UI_ACTIVITY_TYPE,
    A2uiMessages,
    ChatMessage,
    StateSnapshot,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    agui_events,
    agui_messages,
    map_agui_agent,
)
from platform_ai.agui import RUN_FAILED_MESSAGE
from platform_ai.streaming import AgentStreamEvent


def _input(messages: list[dict[str, Any]]) -> RunAgentInput:
    return RunAgentInput.model_validate(
        {
            "threadId": "t1",
            "runId": "r1",
            "state": {},
            "messages": messages,
            "tools": [],
            "context": [],
            "forwardedProps": {},
        }
    )


def _user(text: str) -> dict[str, Any]:
    return {"id": "u1", "role": "user", "content": text}


async def _echo(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
    yield TextDelta("echo: ")
    yield TextDelta(messages[-1].content)


def should_convert_text_messages_when_reading_run_input() -> None:
    run_input = _input(
        [
            {"id": "1", "role": "system", "content": "be brief"},
            {"id": "2", "role": "developer", "content": "dev note"},
            _user("hi"),
            {"id": "3", "role": "assistant", "content": "hello"},
            {"id": "4", "role": "assistant", "content": None},
            {"id": "5", "role": "tool", "content": "42", "toolCallId": "c1"},
        ]
    )

    assert agui_messages(run_input) == [
        ChatMessage(role="system", content="be brief"),
        ChatMessage(role="system", content="dev note"),
        ChatMessage(role="user", content="hi"),
        ChatMessage(role="assistant", content="hello"),
    ]


def should_join_text_parts_when_user_content_is_a_list() -> None:
    run_input = _input(
        [
            {
                "id": "1",
                "role": "user",
                "content": [
                    {"type": "text", "text": "look "},
                    {"type": "text", "text": "here"},
                ],
            }
        ]
    )

    assert agui_messages(run_input) == [ChatMessage(role="user", content="look here")]


async def should_wrap_text_in_one_message_when_streaming_events() -> None:
    events = [event async for event in agui_events(_echo, _input([_user("hi")]))]

    assert [event.type.value for event in events] == [
        "RUN_STARTED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "RUN_FINISHED",
    ]
    assert [event.delta for event in events if event.type.value == "TEXT_MESSAGE_CONTENT"] == [  # type: ignore[attr-defined]  # ty: ignore[missing-attribute]
        "echo: ",
        "hi",
    ]


async def should_map_tool_state_and_ui_events_when_streamer_emits_them() -> None:
    async def streamer(_: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        yield TextDelta("thinking")
        yield ToolCallStarted(call_id="c1", name="search", arguments='{"q": "x"}')
        yield ToolCallFinished(call_id="c1", result="found")
        yield StateSnapshot({"step": 2})
        yield A2uiMessages([{"version": "1.0", "createSurface": {"surfaceId": "main"}}])
        yield TextDelta("done")

    events = [event async for event in agui_events(streamer, _input([_user("go")]))]

    assert [event.type.value for event in events] == [
        "RUN_STARTED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "TOOL_CALL_START",
        "TOOL_CALL_ARGS",
        "TOOL_CALL_END",
        "TOOL_CALL_RESULT",
        "STATE_SNAPSHOT",
        "ACTIVITY_SNAPSHOT",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "RUN_FINISHED",
    ]
    activity = events[9]
    assert activity.activity_type == A2UI_ACTIVITY_TYPE  # type: ignore[attr-defined]  # ty: ignore[missing-attribute]
    assert activity.content["operations"][0]["createSurface"] == {"surfaceId": "main"}  # type: ignore[attr-defined]  # ty: ignore[missing-attribute]
    assert events[7].content == "found"  # type: ignore[attr-defined]  # ty: ignore[missing-attribute]


async def should_end_with_generic_error_when_streamer_fails() -> None:
    async def streamer(_: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        yield TextDelta("partial")
        message = "secret internal detail"
        raise RuntimeError(message)

    events = [event async for event in agui_events(streamer, _input([_user("go")]))]

    assert events[-1].type.value == "RUN_ERROR"
    assert events[-1].message == RUN_FAILED_MESSAGE  # type: ignore[attr-defined]  # ty: ignore[missing-attribute]
    assert "RUN_FINISHED" not in [event.type.value for event in events]


@pytest.fixture
async def agui_client() -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    map_agui_agent(app, path="/agui", streamer=_echo)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def should_stream_server_sent_events_when_posting_run_input(
    agui_client: httpx.AsyncClient,
) -> None:
    body = _input([_user("hi")]).model_dump(mode="json", by_alias=True)

    response = await agui_client.post("/agui", json=body, headers={"accept": "text/event-stream"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    payloads = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert payloads[0]["type"] == "RUN_STARTED"
    assert payloads[0]["threadId"] == "t1"
    assert [
        payload["delta"] for payload in payloads if payload["type"] == "TEXT_MESSAGE_CONTENT"
    ] == [
        "echo: ",
        "hi",
    ]
    assert payloads[-1]["type"] == "RUN_FINISHED"


async def should_reject_request_when_body_is_not_run_input(
    agui_client: httpx.AsyncClient,
) -> None:
    response = await agui_client.post("/agui", json={"messages": "nope"})

    assert response.status_code == 422
