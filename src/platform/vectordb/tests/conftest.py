"""Shared fixtures for vector database tests."""

import re
from collections.abc import AsyncIterator, Sequence
from uuid import UUID

import pytest
from qdrant_client import AsyncQdrantClient

from platform_ai import AIOptions, ChatMessage
from platform_vectordb import (
    InMemoryVectorStore,
    QdrantVectorStore,
    VectorEntity,
    VectorStore,
)

VOCABULARY = ("red", "blue", "shoe", "hat", "phone", "laptop")


class FakeEmbedder:
    """Bag-of-words embedder over a tiny vocabulary."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def embed(self, text: str) -> list[float]:
        self.calls.append(text)
        words = set(re.findall(r"[a-z]+", text.lower()))
        return [1.0 if word in words else 0.0 for word in VOCABULARY]

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        return [await self.embed(text) for text in texts]


class FakeGenerator:
    """Records the conversation and returns a canned explanation."""

    def __init__(self) -> None:
        self.conversations: list[Sequence[ChatMessage]] = []
        self.error: Exception | None = None

    async def generate(self, messages: Sequence[ChatMessage]) -> str:
        self.conversations.append(messages)
        if self.error is not None:
            raise self.error
        return "Here is why these match."


class ProductVector(VectorEntity):
    """Vector entity with filterable payload fields."""

    category: str
    price: float = 0.0


@pytest.fixture
def product_vector_type() -> type[ProductVector]:
    return ProductVector


@pytest.fixture
def make_product():
    def _make(id_: int, description: str, *, category: str = "clothing") -> ProductVector:
        return ProductVector(id=UUID(int=id_), description=description, category=category)

    return _make


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def generator() -> FakeGenerator:
    return FakeGenerator()


@pytest.fixture
def ai_options() -> AIOptions:
    return AIOptions(search_threshold=0.5)


@pytest.fixture(params=["in_memory", "qdrant"])
async def store(request: pytest.FixtureRequest) -> AsyncIterator[VectorStore]:
    """Every store implementation, so the contract tests run against each."""
    if request.param == "in_memory":
        yield InMemoryVectorStore()
        return
    client = AsyncQdrantClient(location=":memory:")
    try:
        yield QdrantVectorStore(client)
    finally:
        await client.close()
