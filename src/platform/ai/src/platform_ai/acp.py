"""Agent Client Protocol (ACP) server for any ``AgentStreamer``.

ACP is how code editors (Zed, JetBrains, VS Code extensions ...) talk to a coding agent over
JSON-RPC on stdio. ``AcpStreamerAgent`` keeps one conversation per ACP session, streams the
answer as ``agent_message_chunk`` updates and reports tool calls; ``run_acp_agent`` serves it on
stdio, or on the given streams.
"""

import asyncio
import logging
from typing import Any, cast
from uuid import uuid4

from acp import (
    PROTOCOL_VERSION,
    Agent,
    Client,
    InitializeResponse,
    NewSessionResponse,
    PromptResponse,
    RequestError,
    run_agent,
)
from acp.schema import (
    AgentMessageChunk,
    AudioContentBlock,
    ClientCapabilities,
    EmbeddedResourceContentBlock,
    ImageContentBlock,
    Implementation,
    ResourceContentBlock,
    TextContentBlock,
    ToolCallProgress,
    ToolCallStart,
)

from platform_ai.protocols import ChatMessage
from platform_ai.streaming import AgentStreamer, TextDelta, ToolCallFinished, ToolCallStarted

logger = logging.getLogger(__name__)

type PromptBlock = (
    TextContentBlock
    | ImageContentBlock
    | AudioContentBlock
    | ResourceContentBlock
    | EmbeddedResourceContentBlock
)


def prompt_text(blocks: list[PromptBlock]) -> str:
    """Flatten the content blocks of a prompt into text.

    Text blocks are kept, resource links become their URI and embedded text resources their text.
    Images and audio carry no text and are skipped.
    """
    parts: list[str] = []
    for block in blocks:
        if isinstance(block, TextContentBlock):
            parts.append(block.text)
        elif isinstance(block, ResourceContentBlock):
            parts.append(block.uri)
        elif isinstance(block, EmbeddedResourceContentBlock):
            text = getattr(block.resource, "text", None)
            if isinstance(text, str):
                parts.append(text)
    return "\n".join(parts)


class AcpStreamerAgent:
    """ACP agent that answers every prompt with an ``AgentStreamer``.

    Each session remembers its conversation. A ``cancel`` notification stops the running prompt,
    which then ends with the ``cancelled`` stop reason.
    """

    def __init__(self, streamer: AgentStreamer, *, name: str, version: str = "0.1.0") -> None:
        self._streamer = streamer
        self._info = Implementation(name=name, version=version)
        self._sessions: dict[str, list[ChatMessage]] = {}
        self._runs: dict[str, asyncio.Task[str]] = {}
        self._client: Client | None = None

    def on_connect(self, conn: Client) -> None:
        """Receive the connection used to send session updates to the client."""
        self._client = conn

    async def initialize(
        self,
        protocol_version: int,  # noqa: ARG002 - the latest version is always answered
        client_capabilities: ClientCapabilities | None = None,  # noqa: ARG002
        client_info: Implementation | None = None,  # noqa: ARG002
        **kwargs: Any,  # noqa: ANN401, ARG002 - ACP passes unstable extension fields
    ) -> InitializeResponse:
        """Answer the handshake with the protocol version and agent information."""
        return InitializeResponse(protocol_version=PROTOCOL_VERSION, agent_info=self._info)

    async def new_session(
        self,
        cwd: str,  # noqa: ARG002 - the agent does not use the workspace folder
        **kwargs: Any,  # noqa: ANN401, ARG002 - ACP passes optional session settings
    ) -> NewSessionResponse:
        """Start an empty conversation."""
        session_id = uuid4().hex
        self._sessions[session_id] = []
        return NewSessionResponse(session_id=session_id)

    async def prompt(
        self,
        prompt: list[PromptBlock],
        session_id: str,
        **kwargs: Any,  # noqa: ANN401, ARG002 - ACP passes optional message ids
    ) -> PromptResponse:
        """Run one turn of the session and stream the answer back."""
        history = self._sessions.get(session_id)
        if history is None:
            raise RequestError.resource_not_found(session_id)
        history.append(ChatMessage(role="user", content=prompt_text(prompt)))
        run = asyncio.create_task(self._stream(session_id, list(history)))
        self._runs[session_id] = run
        try:
            answer = await run
        except asyncio.CancelledError:
            current = asyncio.current_task()
            if run.cancelled() and (current is None or current.cancelling() == 0):
                return PromptResponse(stop_reason="cancelled")
            raise
        finally:
            self._runs.pop(session_id, None)
        history.append(ChatMessage(role="assistant", content=answer))
        return PromptResponse(stop_reason="end_turn")

    async def cancel(
        self,
        session_id: str,
        **kwargs: Any,  # noqa: ANN401, ARG002 - ACP passes optional extension fields
    ) -> None:
        """Stop the prompt that is running in the session, if any."""
        run = self._runs.get(session_id)
        if run is not None:
            run.cancel()

    async def _stream(self, session_id: str, messages: list[ChatMessage]) -> str:
        client = self._client
        if client is None:
            message = "The agent is not connected to a client."
            raise RuntimeError(message)
        answer: list[str] = []
        async for event in self._streamer(messages):
            if isinstance(event, TextDelta):
                answer.append(event.text)
                update = AgentMessageChunk(
                    content=TextContentBlock(text=event.text, type="text"),
                    session_update="agent_message_chunk",
                )
            elif isinstance(event, ToolCallStarted):
                update = ToolCallStart(
                    tool_call_id=event.call_id,
                    title=event.name,
                    kind="other",
                    status="in_progress",
                    raw_input=event.arguments,
                    session_update="tool_call",
                )
            elif isinstance(event, ToolCallFinished):
                update = ToolCallProgress(
                    tool_call_id=event.call_id,
                    status="completed",
                    raw_output=event.result,
                    session_update="tool_call_update",
                )
            else:
                continue
            await client.session_update(session_id=session_id, update=update)
        return "".join(answer)


async def run_acp_agent(
    streamer: AgentStreamer,
    *,
    name: str,
    version: str = "0.1.0",
    input_stream: Any = None,  # noqa: ANN401 - asyncio stream types differ per transport
    output_stream: Any = None,  # noqa: ANN401
) -> None:
    """Serve ``streamer`` as an ACP agent until the client disconnects.

    Without streams the agent speaks over the process's stdin and stdout, which is how editors
    launch ACP agents; nothing else may write to stdout then.
    """
    agent = AcpStreamerAgent(streamer, name=name, version=version)
    # The agent implements the methods it supports; ACP answers the optional rest as unsupported.
    await run_agent(cast("Agent", agent), input_stream=input_stream, output_stream=output_stream)


__all__ = ["AcpStreamerAgent", "prompt_text", "run_acp_agent"]
