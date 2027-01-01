"""Adapters from Pydantic AI to the framework-neutral ``Embedder`` / ``TextGenerator`` contracts."""

from collections.abc import Sequence

from pydantic_ai import Agent
from pydantic_ai.embeddings import Embedder as PydanticEmbedder
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    UserPromptPart,
)

from platform_ai import ChatMessage


class PydanticAIEmbedder:
    """Implements ``platform_ai.Embedder`` with a Pydantic AI embedder."""

    def __init__(self, embedder: PydanticEmbedder) -> None:
        self._embedder = embedder

    async def embed(self, text: str) -> list[float]:
        """Embed one text."""
        result = await self._embedder.embed_query(text)
        return list(result.embeddings[0])

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed several texts, keeping their order."""
        if not texts:
            return []
        result = await self._embedder.embed_documents(list(texts))
        return [list(vector) for vector in result.embeddings]


def to_message_history(messages: Sequence[ChatMessage]) -> list[ModelMessage]:
    """Convert neutral chat messages into Pydantic AI message history.

    Consecutive system and user messages are merged into one request, as the model expects.
    """
    history: list[ModelMessage] = []
    pending: list[SystemPromptPart | UserPromptPart] = []
    for message in messages:
        if message.role == "assistant":
            if pending:
                history.append(ModelRequest(parts=pending))
                pending = []
            history.append(ModelResponse(parts=[TextPart(content=message.content)]))
        elif message.role == "system":
            pending.append(SystemPromptPart(content=message.content))
        else:
            pending.append(UserPromptPart(content=message.content))
    if pending:
        history.append(ModelRequest(parts=pending))
    return history


class PydanticAITextGenerator:
    """Implements ``platform_ai.TextGenerator`` with a Pydantic AI agent."""

    def __init__(self, agent: Agent[None, str]) -> None:
        self._agent = agent

    async def generate(self, messages: Sequence[ChatMessage]) -> str:
        """Return the model's answer to the conversation."""
        result = await self._agent.run(
            message_history=to_message_history(messages),
            infer_name=False,
        )
        return result.output
