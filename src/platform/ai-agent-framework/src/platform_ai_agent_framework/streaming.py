"""Streams an Agent Framework agent as framework-neutral events for AG-UI, ACP and A2UI."""

import json
from collections.abc import AsyncIterator, Sequence
from typing import Any

from agent_framework import SupportsAgentRun

from platform_ai import (
    AgentStreamer,
    AgentStreamEvent,
    ChatMessage,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
)
from platform_ai_agent_framework.adapters import to_framework_messages


def _text(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value, default=str)


def agent_streamer(agent: SupportsAgentRun) -> AgentStreamer:
    """Turn an agent, or a workflow wrapped as an agent, into an ``AgentStreamer``.

    Text updates become ``TextDelta`` events and function calls become ``ToolCallStarted`` and
    ``ToolCallFinished`` events.
    """

    async def stream(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
        updates: Any = agent.run(to_framework_messages(messages), stream=True)
        async for update in updates:
            for content in update.contents:
                match content.type:
                    case "text" if content.text:
                        yield TextDelta(content.text)
                    case "function_call":
                        arguments = content.arguments
                        yield ToolCallStarted(
                            call_id=content.call_id or "",
                            name=content.name or "",
                            arguments=_text(arguments) if arguments else None,
                        )
                    case "function_result":
                        yield ToolCallFinished(
                            call_id=content.call_id or "",
                            result=_text(content.result),
                        )

    return stream


__all__ = ["agent_streamer"]
