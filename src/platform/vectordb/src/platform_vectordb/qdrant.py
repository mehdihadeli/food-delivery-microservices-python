"""Qdrant-backed vector store."""

from collections.abc import Sequence
from uuid import UUID

from qdrant_client import AsyncQdrantClient, models

from platform_vectordb.options import VectorStoreOptions
from platform_vectordb.store import ScoredRecord, VectorFilter, VectorRecord, keyword_score

# Keyword hits are ranked client-side, so this caps how many matches are pulled per query.
MAX_KEYWORD_CANDIDATES = 1000


def create_qdrant_client(options: VectorStoreOptions) -> AsyncQdrantClient:
    """Create a Qdrant client from settings."""
    return AsyncQdrantClient(
        host=options.host,
        grpc_port=options.port,
        prefer_grpc=options.prefer_grpc,
        https=options.use_https,
        api_key=options.api_key.get_secret_value() if options.api_key else None,
    )


def _conditions(filters: VectorFilter | None) -> list[models.Condition]:
    conditions: list[models.Condition] = []
    for key, expected in (filters or {}).items():
        match: models.Match
        if isinstance(expected, list | tuple | set | frozenset):
            match = models.MatchAny(any=list(expected))
        else:
            match = models.MatchValue(value=expected)
        conditions.append(models.FieldCondition(key=key, match=match))
    return conditions


def _scored(
    point: models.ScoredPoint | models.Record, *, score: float | None = None
) -> ScoredRecord:
    return ScoredRecord(
        id=UUID(str(point.id)),
        score=score if score is not None else getattr(point, "score", 0.0),
        payload=point.payload or {},
    )


class QdrantVectorStore:
    """Stores records in Qdrant using cosine distance."""

    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client

    async def ensure_collection(
        self,
        collection: str,
        *,
        vector_size: int,
        full_text_fields: Sequence[str] = (),
    ) -> None:
        """Create the collection and full-text indexes when the collection does not exist."""
        if await self._client.collection_exists(collection):
            return
        await self._client.create_collection(
            collection_name=collection,
            vectors_config=models.VectorParams(size=vector_size, distance=models.Distance.COSINE),
        )
        for field_name in full_text_fields:
            await self._client.create_payload_index(
                collection_name=collection,
                field_name=field_name,
                field_schema=models.TextIndexParams(type=models.TextIndexType.TEXT),
            )

    async def upsert(self, collection: str, records: Sequence[VectorRecord]) -> None:
        """Insert or replace records by id."""
        if not records:
            return
        await self._client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(id=str(r.id), vector=list(r.vector), payload=dict(r.payload))
                for r in records
            ],
        )

    async def delete(self, collection: str, ids: Sequence[UUID]) -> None:
        """Remove records. Unknown ids are ignored."""
        if not ids:
            return
        await self._client.delete(
            collection_name=collection,
            points_selector=models.PointIdsList(points=[str(i) for i in ids]),
        )

    async def count(self, collection: str) -> int:
        """Number of stored records."""
        return (await self._client.count(collection_name=collection)).count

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
        conditions = _conditions(filters)
        response = await self._client.query_points(
            collection_name=collection,
            query=list(vector),
            limit=limit,
            offset=offset,
            query_filter=models.Filter(must=conditions) if conditions else None,
            score_threshold=score_threshold,
            with_payload=True,
        )
        return [_scored(point) for point in response.points]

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
        terms = [k for k in keywords if k.strip()]
        if not terms:
            return []
        any_keyword = models.Filter(
            should=[
                models.FieldCondition(key=field, match=models.MatchText(text=term))
                for term in terms
            ]
        )
        points, _ = await self._client.scroll(
            collection_name=collection,
            scroll_filter=models.Filter(must=[*_conditions(filters), any_keyword]),
            limit=MAX_KEYWORD_CANDIDATES,
            with_payload=True,
        )
        # Qdrant already filtered by token match, so every point is a hit; the substring count only
        # orders them, and tokenizer-only matches (for example stemming) keep a minimum score of 1.
        hits = [
            _scored(
                p,
                score=max(keyword_score(str((p.payload or {}).get(field) or ""), terms), 1.0),
            )
            for p in points
        ]
        hits.sort(key=lambda h: (-h.score, str(h.id)))
        return hits[offset : offset + limit]
