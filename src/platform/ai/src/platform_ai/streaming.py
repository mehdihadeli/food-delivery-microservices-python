"""Framework-neutral streaming contract shared by the AG-UI, ACP and A2UI integrations.

Each ``platform-ai-*`` package turns its own agent (or workflow) into an ``AgentStreamer``: a
function from a conversation to a stream of ``AgentStreamEvent``. The protocol adapters in this
package only depend on that contract, so one implementation serves every protocol.
"""

from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from platform_ai.protocols import ChatMessage


@dataclass(frozen=True, slots=True)
class TextDelta:
    """A piece of the assistant's answer."""

    text: str


@dataclass(frozen=True, slots=True)
class ToolCallStarted:
    """The agent started calling a tool.

    Attributes:
        call_id: Identifier that pairs this event with its ``ToolCallFinished``.
        name: Name of the tool.
        arguments: JSON text of the arguments, when known at the start of the call.
    """

    call_id: str
    name: str
    arguments: str | None = None


@dataclass(frozen=True, slots=True)
class ToolCallFinished:
    """A tool call returned."""

    call_id: str
    result: str


@dataclass(frozen=True, slots=True)
class StateSnapshot:
    """The complete shared state of the agent at this point of the run."""

    state: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class A2uiMessages:
    """Validated A2UI messages (``createSurface``, ``updateComponents`` ...) in wire format."""

    messages: Sequence[Mapping[str, Any]]


type AgentStreamEvent = (
    TextDelta | ToolCallStarted | ToolCallFinished | StateSnapshot | A2uiMessages
)
type AgentStreamer = Callable[[Sequence[ChatMessage]], AsyncIterator[AgentStreamEvent]]


async def collect_text(events: AsyncIterator[AgentStreamEvent]) -> str:
    """Join the text deltas of a stream into the full answer."""
    return "".join([event.text async for event in events if isinstance(event, TextDelta)])


__all__ = [
    "A2uiMessages",
    "AgentStreamEvent",
    "AgentStreamer",
    "StateSnapshot",
    "TextDelta",
    "ToolCallFinished",
    "ToolCallStarted",
    "collect_text",
]
