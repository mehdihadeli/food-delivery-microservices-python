"""Streams a Pydantic AI agent as framework-neutral events for AG-UI, ACP and A2UI."""

import json
from collections.abc import AsyncIterator, Sequence
from typing import Any

from pydantic_ai import Agent
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
)

from platform_ai import (
    AgentStreamer,
    AgentStreamEvent,
    ChatMessage,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
)
from platform_ai_pydantic_ai.adapters import to_message_history


def _result_text(content: object) -> str:
    return content if isinstance(content, str) else json.dumps(content, default=str)


def agent_streamer(agent: Agent[Any, str]) -> AgentStreamer:
    """Turn an agent into an ``AgentStreamer``.

    Text parts become ``TextDelta`` events and function tool calls become ``ToolCallStarted`` and
    ``ToolCallFinished`` events. The conversation is passed as message history, so the model must
    support streaming.
    """

    async def stream(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        async with agent.run_stream_events(
            message_history=to_message_history(messages),
            infer_name=False,
        ) as events:
            async for event in events:
                match event:
                    case PartStartEvent(part=TextPart(content=text)) if text:
                        yield TextDelta(text)
                    case PartDeltaEvent(delta=TextPartDelta(content_delta=text)) if text:
                        yield TextDelta(text)
                    case FunctionToolCallEvent(part=call):
                        yield ToolCallStarted(
                            call_id=call.tool_call_id,
                            name=call.tool_name,
                            arguments=call.args_as_json_str(),
                        )
                    case FunctionToolResultEvent(part=result):
                        yield ToolCallFinished(
                            call_id=result.tool_call_id,
                            result=_result_text(result.content),
                        )

    return stream


__all__ = ["agent_streamer"]
