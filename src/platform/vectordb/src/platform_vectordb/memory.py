"""In-memory vector store for tests and local development."""

import math
from collections.abc import Sequence
from uuid import UUID

from platform_vectordb.store import (
    ScoredRecord,
    VectorFilter,
    VectorRecord,
    keyword_score,
    matches_filters,
)


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm = math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right))
    return dot / norm if norm else 0.0


class InMemoryVectorStore:
    """Stores records in process memory and searches them by cosine similarity."""

    def __init__(self) -> None:
        self._collections: dict[str, dict[UUID, VectorRecord]] = {}
        self._sizes: dict[str, int] = {}

    def _collection(self, name: str) -> dict[UUID, VectorRecord]:
        try:
            return self._collections[name]
        except KeyError:
            message = f"Collection '{name}' does not exist."
            raise KeyError(message) from None

    async def ensure_collection(
        self,
        collection: str,
        *,
        vector_size: int,
        full_text_fields: Sequence[str] = (),
    ) -> None:
        """Create the collection when it does not exist."""
        del full_text_fields  # Keyword matching scans payloads, so no index is needed.
        self._collections.setdefault(collection, {})
        self._sizes.setdefault(collection, vector_size)

    async def upsert(self, collection: str, records: Sequence[VectorRecord]) -> None:
        """Insert or replace records by id."""
        items = self._collection(collection)
        size = self._sizes[collection]
        for record in records:
            if len(record.vector) != size:
                message = f"Vector has {len(record.vector)} dimensions, expected {size}."
                raise ValueError(message)
            items[record.id] = record

    async def delete(self, collection: str, ids: Sequence[UUID]) -> None:
        """Remove records. Unknown ids are ignored."""
        items = self._collection(collection)
        for record_id in ids:
            items.pop(record_id, None)

    async def count(self, collection: str) -> int:
        """Number of stored records."""
        return len(self._collection(collection))

    async def search(  # noqa: PLR0913
        self,
        collection: str,
        vector: Sequence[float],
        *,
        limit: int,
        offset: int = 0,
        filters: VectorFilter | None = None,
        score_threshold: float | None = None,
    ) -> list[ScoredRecord]:
        """Return the nearest records, best first."""
        scored = [
            ScoredRecord(id=r.id, score=_cosine(vector, r.vector), payload=r.payload)
            for r in self._collection(collection).values()
            if matches_filters(r.payload, filters)
        ]
        if score_threshold is not None:
            scored = [s for s in scored if s.score >= score_threshold]
        scored.sort(key=lambda s: (-s.score, str(s.id)))
        return scored[offset : offset + limit]

    async def keyword_search(  # noqa: PLR0913
        self,
        collection: str,
        *,
        keywords: Sequence[str],
        field: str,
        limit: int,
        offset: int = 0,
        filters: VectorFilter | None = None,
    ) -> list[ScoredRecord]:
        """Return records whose ``field`` contains keywords, ranked by how many keywords match."""
        scored = [
            ScoredRecord(
                id=r.id,
                score=keyword_score(str(r.payload.get(field) or ""), keywords),
                payload=r.payload,
            )
            for r in self._collection(collection).values()
            if matches_filters(r.payload, filters)
        ]
        hits = [s for s in scored if s.score > 0]
        hits.sort(key=lambda s: (-s.score, str(s.id)))
        return hits[offset : offset + limit]
