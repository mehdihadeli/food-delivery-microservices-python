"""Adapters from LangChain to the framework-neutral ``Embedder`` / ``TextGenerator`` contracts."""

from collections.abc import Sequence

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from platform_ai import ChatMessage


def message_text(message: BaseMessage) -> str:
    """Return the plain text of a message, joining the text blocks of structured content."""
    content = message.content
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif block.get("type") == "text":
            parts.append(str(block.get("text", "")))
    return "".join(parts)


def to_langchain_messages(messages: Sequence[ChatMessage]) -> list[BaseMessage]:
    """Convert neutral chat messages into LangChain messages."""
    converted: list[BaseMessage] = []
    for message in messages:
        match message.role:
            case "system":
                converted.append(SystemMessage(content=message.content))
            case "assistant":
                converted.append(AIMessage(content=message.content))
            case _:
                converted.append(HumanMessage(content=message.content))
    return converted


class LangChainEmbedder:
    """Implements ``platform_ai.Embedder`` with a LangChain embeddings model."""

    def __init__(self, embeddings: Embeddings) -> None:
        self._embeddings = embeddings

    async def embed(self, text: str) -> list[float]:
        """Embed one text."""
        return list(await self._embeddings.aembed_query(text))

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed several texts, keeping their order."""
        if not texts:
            return []
        vectors = await self._embeddings.aembed_documents(list(texts))
        return [list(vector) for vector in vectors]


class LangChainTextGenerator:
    """Implements ``platform_ai.TextGenerator`` with a LangChain chat model."""

    def __init__(self, model: BaseChatModel) -> None:
        self._model = model

    async def generate(self, messages: Sequence[ChatMessage]) -> str:
        """Return the model's answer to the conversation."""
        reply = await self._model.ainvoke(to_langchain_messages(messages))
        return message_text(reply)
