"""Local explanation generator used when no language model is configured."""

from collections.abc import Sequence

from platform_ai import ChatMessage


class LocalExplanation:
    async def generate(self, messages: Sequence[ChatMessage]) -> str:  # noqa: ARG002
        return "Ranked by keyword overlap with the demo vocabulary."
