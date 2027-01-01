"""Adapters from Agent Framework to the framework-neutral ``Embedder`` / ``TextGenerator``."""

from collections.abc import Sequence
from typing import Any

from agent_framework import Message

from platform_ai import ChatMessage


class AgentFrameworkEmbedder:
    """Implements ``platform_ai.Embedder`` with an Agent Framework embedding client."""

    def __init__(self, client: Any) -> None:  # noqa: ANN401 - any client exposing get_embeddings
        self._client = client

    async def embed(self, text: str) -> list[float]:
        """Embed one text."""
        return (await self.embed_many([text]))[0]

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed several texts, keeping their order."""
        if not texts:
            return []
        embeddings = await self._client.get_embeddings(list(texts))
        return [list(embedding.vector) for embedding in embeddings]


def to_framework_messages(messages: Sequence[ChatMessage]) -> list[Message]:
    """Convert neutral chat messages into Agent Framework messages."""
    return [Message(role=message.role, contents=[message.content]) for message in messages]


class AgentFrameworkTextGenerator:
    """Implements ``platform_ai.TextGenerator`` with an Agent Framework chat client."""

    def __init__(self, client: Any, *, options: Any = None) -> None:  # noqa: ANN401
        self._client = client
        self._options = options

    async def generate(self, messages: Sequence[ChatMessage]) -> str:
        """Return the model's answer to the conversation."""
        response = await self._client.get_response(
            to_framework_messages(messages), options=self._options
        )
        return response.text
