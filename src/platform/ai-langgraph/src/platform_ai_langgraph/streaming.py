"""Streams a LangGraph agent or workflow as framework-neutral events for AG-UI, ACP and A2UI."""

import json
from collections.abc import AsyncIterator, Sequence
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolMessage

from platform_ai import (
    AgentStreamer,
    AgentStreamEvent,
    ChatMessage,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
)
from platform_ai_langgraph.adapters import message_text, to_langchain_messages
from platform_ai_langgraph.agents import Agent


def _tool_starts(message: BaseMessage, seen: set[str]) -> list[ToolCallStarted]:
    starts: list[ToolCallStarted] = []
    if isinstance(message, AIMessageChunk):
        # Streamed calls: the name and id arrive in the first chunk, arguments in later ones.
        for chunk in message.tool_call_chunks:
            call_id, name = chunk.get("id"), chunk.get("name")
            if call_id and name and call_id not in seen:
                seen.add(call_id)
                starts.append(ToolCallStarted(call_id=call_id, name=name))
    elif isinstance(message, AIMessage):
        for call in message.tool_calls:
            call_id = call["id"]
            if call_id and call_id not in seen:
                seen.add(call_id)
                starts.append(
                    ToolCallStarted(
                        call_id=call_id,
                        name=call["name"],
                        arguments=json.dumps(call["args"]),
                    )
                )
    return starts


def agent_streamer(agent: Agent) -> AgentStreamer:
    """Turn a LangGraph agent, or any graph with a ``messages`` state, into an ``AgentStreamer``.

    Model text becomes ``TextDelta`` events; tool calls and their results become
    ``ToolCallStarted`` and ``ToolCallFinished`` events.
    """

    async def stream(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        seen_calls: set[str] = set()
        async for item in agent.astream(
            {"messages": to_langchain_messages(messages)},
            stream_mode="messages",
        ):
            message = _message_of(item)
            if message is None:
                continue
            for started in _tool_starts(message, seen_calls):
                yield started
            if isinstance(message, ToolMessage):
                yield ToolCallFinished(call_id=message.tool_call_id, result=message_text(message))
            elif isinstance(message, AIMessage) and (text := message_text(message)):
                yield TextDelta(text)

    return stream


def _message_of(item: Any) -> BaseMessage | None:  # noqa: ANN401 - LangGraph yields (message, metadata)
    message = item[0] if isinstance(item, tuple) else item
    return message if isinstance(message, BaseMessage) else None


__all__ = ["agent_streamer"]
