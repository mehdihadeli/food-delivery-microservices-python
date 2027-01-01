"""Tests for the neutral Embedder / TextGenerator adapters."""

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from platform_ai import ChatMessage, Embedder, TextGenerator
from platform_ai_langgraph import (
    LangChainEmbedder,
    LangChainTextGenerator,
    message_text,
    to_langchain_messages,
)


class _LengthEmbeddings(Embeddings):
    """Embeds each text as ``[len(text)]``."""

    def __init__(self) -> None:
        self.batches = 0

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.batches += 1
        return [[float(len(text))] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text))]


def should_convert_roles_when_building_langchain_messages() -> None:
    messages = [
        ChatMessage(role="system", content="rules"),
        ChatMessage(role="user", content="hi"),
        ChatMessage(role="assistant", content="hello"),
    ]

    converted = to_langchain_messages(messages)

    assert [type(m) for m in converted] == [SystemMessage, HumanMessage, AIMessage]
    assert [m.content for m in converted] == ["rules", "hi", "hello"]


def should_join_text_blocks_when_message_content_is_structured() -> None:
    message = AIMessage(content=["a", {"type": "text", "text": "b"}, {"type": "image"}])

    assert message_text(message) == "ab"


def should_return_content_when_message_content_is_text() -> None:
    assert message_text(AIMessage(content="plain")) == "plain"


async def should_embed_one_text_when_using_the_embedder() -> None:
    embedder = LangChainEmbedder(_LengthEmbeddings())

    assert isinstance(embedder, Embedder)
    assert await embedder.embed("abc") == [3.0]


async def should_keep_order_when_embedding_many_texts() -> None:
    embeddings = _LengthEmbeddings()
    embedder = LangChainEmbedder(embeddings)

    assert await embedder.embed_many(["a", "abc", "ab"]) == [[1.0], [3.0], [2.0]]
    assert embeddings.batches == 1


async def should_skip_the_model_when_embedding_no_texts() -> None:
    embeddings = _LengthEmbeddings()

    assert await LangChainEmbedder(embeddings).embed_many([]) == []
    assert embeddings.batches == 0


async def should_return_model_answer_when_generating_text(echo_model: BaseChatModel) -> None:
    generator = LangChainTextGenerator(echo_model)

    answer = await generator.generate([ChatMessage(role="user", content="ping")])

    assert isinstance(generator, TextGenerator)
    assert answer == "echo: ping"
