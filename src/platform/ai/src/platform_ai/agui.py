"""AG-UI endpoint for any ``AgentStreamer``.

AG-UI is the protocol CopilotKit and other agentic front ends use to talk to an agent: the client
POSTs a ``RunAgentInput`` and receives a stream of server-sent events. ``map_agui_agent`` hosts a
streamer at a route; ``agui_events`` is the transport-free event mapping.
"""

import logging
from collections.abc import AsyncIterator, Sequence
from typing import Final
from uuid import uuid4

from ag_ui.core import (
    ActivitySnapshotEvent,
    BaseEvent,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedEvent,
    RunStartedEvent,
    StateSnapshotEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    ToolCallArgsEvent,
    ToolCallEndEvent,
    ToolCallResultEvent,
    ToolCallStartEvent,
)
from ag_ui.encoder import EventEncoder
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

from platform_ai.protocols import ChatMessage, ChatRole
from platform_ai.streaming import (
    A2uiMessages,
    AgentStreamer,
    StateSnapshot,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
)

logger = logging.getLogger(__name__)

A2UI_ACTIVITY_TYPE: Final = "a2ui-surface"
RUN_FAILED_MESSAGE: Final = "The agent run failed."

_ROLES: Final[dict[str, ChatRole]] = {
    "user": "user",
    "assistant": "assistant",
    "system": "system",
    "developer": "system",
}


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, Sequence):
        return "".join(
            text for part in content if isinstance(text := getattr(part, "text", None), str)
        )
    return ""


def agui_messages(input_data: RunAgentInput) -> list[ChatMessage]:
    """Convert the conversation of a run into neutral chat messages.

    Tool, activity and reasoning messages carry no chat text and are skipped, as are messages
    without text.
    """
    messages: list[ChatMessage] = []
    for message in input_data.messages:
        role = _ROLES.get(message.role)
        text = _content_text(getattr(message, "content", None))
        if role is not None and text:
            messages.append(ChatMessage(role=role, content=text))
    return messages


async def agui_events(
    streamer: AgentStreamer,
    input_data: RunAgentInput,
) -> AsyncIterator[BaseEvent]:
    """Run ``streamer`` on the conversation of ``input_data`` and yield AG-UI events.

    A failing run ends with a ``RUN_ERROR`` event that carries a generic message; the exception is
    logged, not sent to the client.
    """
    yield RunStartedEvent(thread_id=input_data.thread_id, run_id=input_data.run_id)
    open_message: str | None = None
    try:
        async for event in streamer(agui_messages(input_data)):
            if isinstance(event, TextDelta):
                if open_message is None:
                    open_message = str(uuid4())
                    yield TextMessageStartEvent(message_id=open_message, role="assistant")
                yield TextMessageContentEvent(message_id=open_message, delta=event.text)
                continue
            if open_message is not None:
                yield TextMessageEndEvent(message_id=open_message)
                open_message = None
            for mapped in _map_event(event):
                yield mapped
    except Exception:
        logger.exception("AG-UI run %s failed", input_data.run_id)
        yield RunErrorEvent(message=RUN_FAILED_MESSAGE)
        return
    if open_message is not None:
        yield TextMessageEndEvent(message_id=open_message)
    yield RunFinishedEvent(thread_id=input_data.thread_id, run_id=input_data.run_id)


def _map_event(
    event: ToolCallStarted | ToolCallFinished | StateSnapshot | A2uiMessages,
) -> list[BaseEvent]:
    match event:
        case ToolCallStarted():
            mapped: list[BaseEvent] = [
                ToolCallStartEvent(tool_call_id=event.call_id, tool_call_name=event.name)
            ]
            if event.arguments:
                mapped.append(ToolCallArgsEvent(tool_call_id=event.call_id, delta=event.arguments))
            mapped.append(ToolCallEndEvent(tool_call_id=event.call_id))
            return mapped
        case ToolCallFinished():
            return [
                ToolCallResultEvent(
                    message_id=str(uuid4()),
                    tool_call_id=event.call_id,
                    content=event.result,
                )
            ]
        case StateSnapshot():
            return [StateSnapshotEvent(snapshot=dict(event.state))]
        case A2uiMessages():
            return [
                ActivitySnapshotEvent(
                    message_id=str(uuid4()),
                    activity_type=A2UI_ACTIVITY_TYPE,
                    content={"operations": [dict(message) for message in event.messages]},
                )
            ]


def map_agui_agent(app: FastAPI, *, path: str, streamer: AgentStreamer) -> None:
    """Serve ``streamer`` as an AG-UI agent: ``POST {path}`` streams the run as server-sent events.

    The response is a server-sent event stream (``EventEncoder`` negotiates the format).
    """

    async def run(input_data: RunAgentInput, request: Request) -> StreamingResponse:
        encoder = EventEncoder(accept=request.headers.get("accept", ""))

        async def encoded() -> AsyncIterator[str]:
            async for event in agui_events(streamer, input_data):
                yield encoder.encode(event)

        return StreamingResponse(encoded(), media_type=encoder.get_content_type())

    app.add_api_route(path, run, methods=["POST"])


__all__ = [
    "A2UI_ACTIVITY_TYPE",
    "RUN_FAILED_MESSAGE",
    "agui_events",
    "agui_messages",
    "map_agui_agent",
]
