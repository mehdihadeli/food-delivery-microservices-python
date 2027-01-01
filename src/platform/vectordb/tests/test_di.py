"""Tests for the dishka provider and the Qdrant client factory."""

from collections.abc import Sequence

from dishka import Provider, Scope, make_async_container, provide
from pydantic import SecretStr

from platform_ai import AIOptions, ChatMessage, Embedder, TextGenerator
from platform_vectordb import (
    InMemoryVectorStore,
    QdrantVectorStore,
    SemanticSearch,
    VectorDBProvider,
    VectorDBType,
    VectorStore,
    VectorStoreOptions,
    create_qdrant_client,
)


class _Embedder:
    async def embed(self, text: str) -> list[float]:
        return [1.0]

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0] for _ in texts]


class _Generator:
    async def generate(self, messages: Sequence[ChatMessage]) -> str:
        return "ok"


class _AIStubs(Provider):
    @provide(scope=Scope.APP)
    def embedder(self) -> Embedder:
        return _Embedder()

    @provide(scope=Scope.APP)
    def generator(self) -> TextGenerator:
        return _Generator()

    @provide(scope=Scope.APP)
    def options(self) -> AIOptions:
        return AIOptions(search_threshold=0.5)


async def should_provide_in_memory_store_and_search_when_type_is_in_memory() -> None:
    container = make_async_container(
        VectorDBProvider(vector_db_type=VectorDBType.IN_MEMORY),
        _AIStubs(),
    )

    store = await container.get(VectorStore)
    search = await container.get(SemanticSearch)
    await container.close()

    assert isinstance(store, InMemoryVectorStore)
    assert isinstance(search, SemanticSearch)


async def should_provide_qdrant_store_and_close_client_when_type_is_qdrant() -> None:
    container = make_async_container(
        VectorDBProvider(options=VectorStoreOptions(prefer_grpc=False)),
        _AIStubs(),
    )

    store = await container.get(VectorStore)
    await container.close()

    assert isinstance(store, QdrantVectorStore)


async def should_reuse_one_store_when_resolved_twice() -> None:
    container = make_async_container(
        VectorDBProvider(vector_db_type=VectorDBType.IN_MEMORY),
        _AIStubs(),
    )

    first = await container.get(VectorStore)
    second = await container.get(VectorStore)
    await container.close()

    assert first is second


async def should_build_client_from_options_when_creating_qdrant_client() -> None:
    client = create_qdrant_client(
        VectorStoreOptions(
            host="qdrant.internal",
            api_key=SecretStr("k"),
            use_https=True,
            prefer_grpc=False,
            port=6333,
        )
    )

    try:
        assert client.init_options["host"] == "qdrant.internal"
        assert client.init_options["api_key"] == "k"
    finally:
        await client.close()
