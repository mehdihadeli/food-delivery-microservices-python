"""Vector store contract and the records it exchanges."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

#: Equality filters on payload fields. A list, tuple or set value means "any of these values".
VectorFilter = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class VectorRecord:
    """A point to store."""

    id: UUID
    vector: Sequence[float]
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ScoredRecord:
    """A search hit. Higher scores are more relevant."""

    id: UUID
    score: float
    payload: Mapping[str, Any] = field(default_factory=dict)


@runtime_checkable
class VectorStore(Protocol):
    """Collection-oriented vector storage with similarity and keyword search."""

    async def ensure_collection(
        self,
        collection: str,
        *,
        vector_size: int,
        full_text_fields: Sequence[str] = (),
    ) -> None:
        """Create the collection when it does not exist."""
        ...

    async def upsert(self, collection: str, records: Sequence[VectorRecord]) -> None:
        """Insert or replace records by id."""
        ...

    async def delete(self, collection: str, ids: Sequence[UUID]) -> None:
        """Remove records. Unknown ids are ignored."""
        ...

    async def count(self, collection: str) -> int:
        """Number of stored records."""
        ...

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
        ...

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
        ...


def matches_filters(payload: Mapping[str, Any], filters: VectorFilter | None) -> bool:
    """Check a payload against equality / any-of filters."""
    if not filters:
        return True
    for key, expected in filters.items():
        actual = payload.get(key)
        if isinstance(expected, list | tuple | set | frozenset):
            if actual not in expected:
                return False
        elif actual != expected:
            return False
    return True


def keyword_score(text: str | None, keywords: Sequence[str]) -> float:
    """Count how many keywords occur in ``text``, ignoring case."""
    if not text:
        return 0.0
    lowered = text.lower()
    return float(sum(1 for keyword in keywords if keyword.strip() and keyword.lower() in lowered))
