"""Small contracts that let building blocks (such as vector search) stay framework-neutral."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

ChatRole = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """One message of a chat conversation."""

    role: ChatRole
    content: str


@runtime_checkable
class Embedder(Protocol):
    """Turns text into embedding vectors."""

    async def embed(self, text: str) -> list[float]:
        """Embed one text."""
        ...

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed several texts, keeping their order."""
        ...


@runtime_checkable
class TextGenerator(Protocol):
    """Generates text from a conversation using the configured chat model."""

    async def generate(self, messages: Sequence[ChatMessage]) -> str:
        """Return the model's answer to the conversation."""
        ...
