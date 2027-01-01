"""A2UI (Agent-to-UI) support for any ``AgentStreamer``.

A2UI lets an agent describe an interactive UI that the client renders with its own widgets. The
model is prompted to write the UI in the compact *A2UI Express* format between ``<a2ui>`` tags;
``A2uiSupport`` adds that contract to the agent instructions and turns the streamed answer into
text plus validated A2UI messages (``A2uiMessages`` events). The messages reach the client through
a transport such as AG-UI (see ``platform_ai.agui``).

Model output is untrusted. Blocks that fail validation against the catalog are dropped and logged.
"""

import logging
from collections.abc import AsyncIterator, Sequence

from a2ui.core import CatalogApi
from a2ui.core.basic_catalog import BasicCatalog
from a2ui.parser import A2uiPart, ErrorPart, TextPart
from a2ui.parser.messages import to_message_dicts
from a2ui.processor import A2uiRequestProcessor

from platform_ai.protocols import ChatMessage
from platform_ai.streaming import A2uiMessages, AgentStreamer, AgentStreamEvent, TextDelta

logger = logging.getLogger(__name__)

DEFAULT_PROTOCOL_VERSION = "1.0"


class A2uiSupport:
    """Prompt contract and output parser for one set of A2UI catalogs.

    Args:
        catalogs: Component catalogs the model may use; the basic catalog by default.
        version: Protocol version of the default basic catalog.
    """

    def __init__(
        self,
        *,
        catalogs: Sequence[CatalogApi] | None = None,
        version: str = DEFAULT_PROTOCOL_VERSION,
    ) -> None:
        self._processor = A2uiRequestProcessor(catalogs=catalogs or [BasicCatalog(version)])

    @property
    def prompt_snippet(self) -> str:
        """Instructions that teach the model to answer with A2UI."""
        return self._processor.prompt_snippet

    def instructions(self, base: str) -> str:
        """Return ``base`` followed by the A2UI instructions."""
        return f"{base}\n\n{self.prompt_snippet}"

    def wrap(self, streamer: AgentStreamer) -> AgentStreamer:
        """Return a streamer whose text deltas are split into text and ``A2uiMessages`` events.

        Other events pass through unchanged. Rejected UI blocks are logged and dropped.
        """

        async def stream(messages: Sequence[ChatMessage]) -> AsyncIterator[AgentStreamEvent]:
            response = self._processor.open_stream(after_rejected_block="continue")
            async for event in streamer(messages):
                if isinstance(event, TextDelta):
                    for mapped in _map_parts(response.feed(event.text)):
                        yield mapped
                else:
                    yield event
            for mapped in _map_parts(response.close()):
                yield mapped

        return stream


def _map_parts(parts: Sequence[TextPart | A2uiPart | ErrorPart]) -> list[AgentStreamEvent]:
    events: list[AgentStreamEvent] = []
    for part in parts:
        if isinstance(part, TextPart):
            if part.text:
                events.append(TextDelta(part.text))
        elif isinstance(part, A2uiPart):
            events.append(A2uiMessages(to_message_dicts(part.a2ui)))
        else:
            logger.warning("Rejected an A2UI block from the model: %s", part.error)
    return events


__all__ = ["DEFAULT_PROTOCOL_VERSION", "A2uiSupport"]
