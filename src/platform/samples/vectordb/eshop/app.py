"""FastAPI application wiring: vector store lifecycle and routers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from os import environ

from fastapi import FastAPI
from qdrant_client import AsyncQdrantClient

from eshop.embedding import LocalEmbedder
from eshop.explanation import LocalExplanation
from eshop.ingestion import ingest_catalog
from eshop.routes.products import router as products_router
from eshop.routes.search import router as search_router
from platform_ai import AIOptions
from platform_vectordb import InMemoryVectorStore, QdrantVectorStore, SemanticSearch, VectorStore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Build the vector store and search service once per application start.

    Set ESHOP_VECTOR_STORE=qdrant to use an in-memory Qdrant instead of the default store.
    """
    qdrant_client: AsyncQdrantClient | None = None
    if environ.get("ESHOP_VECTOR_STORE") == "qdrant":
        qdrant_client = AsyncQdrantClient(location=":memory:")
        store: VectorStore = QdrantVectorStore(qdrant_client)
    else:
        store = InMemoryVectorStore()
    await ingest_catalog(store)
    app.state.search = SemanticSearch(
        store=store,
        embedder=LocalEmbedder(),
        generator=LocalExplanation(),
        options=AIOptions(),
    )
    try:
        yield
    finally:
        if qdrant_client is not None:
            await qdrant_client.close()


def create_app() -> FastAPI:
    app = FastAPI(title="Food e-shop product search", lifespan=lifespan)
    app.include_router(products_router)
    app.include_router(search_router)
    return app
