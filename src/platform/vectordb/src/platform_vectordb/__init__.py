"""Vector store abstraction with Qdrant and in-memory stores, ingestion, and AI-explained search."""

from platform_vectordb.di import VectorDBProvider
from platform_vectordb.ingestor import DataIngestor
from platform_vectordb.memory import InMemoryVectorStore
from platform_vectordb.options import (
    DEFAULT_VECTOR_SIZE,
    VectorDBType,
    VectorEntity,
    VectorStoreOptions,
    collection_name_for,
)
from platform_vectordb.qdrant import QdrantVectorStore, create_qdrant_client
from platform_vectordb.search import (
    DEFAULT_INIT_PROMPT,
    NO_MATCH_MESSAGE,
    SemanticSearch,
    VectorSearchResult,
    reciprocal_rank_fusion,
)
from platform_vectordb.store import (
    ScoredRecord,
    VectorFilter,
    VectorRecord,
    VectorStore,
    keyword_score,
    matches_filters,
)

__all__ = [
    "DEFAULT_INIT_PROMPT",
    "DEFAULT_VECTOR_SIZE",
    "NO_MATCH_MESSAGE",
    "DataIngestor",
    "InMemoryVectorStore",
    "QdrantVectorStore",
    "ScoredRecord",
    "SemanticSearch",
    "VectorDBProvider",
    "VectorDBType",
    "VectorEntity",
    "VectorFilter",
    "VectorRecord",
    "VectorSearchResult",
    "VectorStore",
    "VectorStoreOptions",
    "collection_name_for",
    "create_qdrant_client",
    "keyword_score",
    "matches_filters",
    "reciprocal_rank_fusion",
]
