"""Dishka provider for the vector store and search services."""

from collections.abc import AsyncIterator

from dishka import Provider, Scope, provide

from platform_ai import AIOptions, Embedder, TextGenerator
from platform_vectordb.memory import InMemoryVectorStore
from platform_vectordb.options import VectorDBType, VectorStoreOptions
from platform_vectordb.qdrant import QdrantVectorStore, create_qdrant_client
from platform_vectordb.search import SemanticSearch
from platform_vectordb.store import VectorStore


class VectorDBProvider(Provider):
    """Registers the vector store chosen by ``VectorDBType`` and ``SemanticSearch``.

    ``SemanticSearch`` also needs ``AIOptions``, ``Embedder`` and ``TextGenerator`` from the
    container, which ``AIProvider`` and a framework package provide.
    """

    def __init__(
        self,
        vector_db_type: VectorDBType = VectorDBType.QDRANT,
        options: VectorStoreOptions | None = None,
    ) -> None:
        super().__init__()
        self._vector_db_type = vector_db_type
        self._options = options or VectorStoreOptions()

    @provide(scope=Scope.APP)
    def options(self) -> VectorStoreOptions:
        return self._options

    @provide(scope=Scope.APP)
    async def store(self, options: VectorStoreOptions) -> AsyncIterator[VectorStore]:
        if self._vector_db_type is VectorDBType.IN_MEMORY:
            yield InMemoryVectorStore()
            return
        client = create_qdrant_client(options)
        try:
            yield QdrantVectorStore(client)
        finally:
            await client.close()

    @provide(scope=Scope.APP)
    def semantic_search(
        self,
        store: VectorStore,
        embedder: Embedder,
        generator: TextGenerator,
        options: AIOptions,
    ) -> SemanticSearch:
        return SemanticSearch(
            store=store,
            embedder=embedder,
            generator=generator,
            options=options,
        )
