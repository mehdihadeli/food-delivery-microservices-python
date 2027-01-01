"""Semantic and hybrid search with an AI-written explanation of the results."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from logging import getLogger
from uuid import UUID

from pydantic_core import to_json

from platform_ai import AIOptions, ChatMessage, Embedder, TextGenerator
from platform_vectordb.options import VectorEntity, collection_name_for
from platform_vectordb.store import ScoredRecord, VectorFilter, VectorStore

logger = getLogger(__name__)

NO_MATCH_MESSAGE = "No matching results found."

# Standard reciprocal rank fusion constant.
RRF_K = 60

DEFAULT_INIT_PROMPT = """
You are an intelligent, friendly shopping assistant designed to help users understand their \
search results.

Follow these guidelines in every response:
- Always respond in a warm, professional, and conversational tone.
- Clearly explain how the results relate to the user's search intent.
- When items are found, highlight 2-3 key details per item (e.g., name, description, price, \
standout feature) and briefly compare them to aid decision-making.
- If no items match, empathetically explain the lack of results and suggest trying alternative \
terms.
- Never mention internal processes, AI, or technical terms; keep it shopper-focused.
- Do NOT retain or reference past interactions; treat each query as independent.
- Keep responses concise: 1-2 short paragraphs max.
"""

_EXPLANATION_REQUEST = (
    "Based on the guidelines above, generate a helpful, natural-language explanation of these "
    "results for the user."
)


@dataclass(slots=True)
class VectorSearchResult[TEntity]:
    """Entities found by a search plus the explanation shown to the user."""

    search: str
    data: list[TEntity] = field(default_factory=list)
    ai_explanation_message: str = NO_MATCH_MESSAGE


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[ScoredRecord]],
    *,
    k: int = RRF_K,
) -> list[ScoredRecord]:
    """Merge ranked lists into one list scored by ``sum(1 / (k + rank))``, best first."""
    fused: dict[UUID, float] = {}
    payloads: dict[UUID, ScoredRecord] = {}
    for ranking in rankings:
        for rank, record in enumerate(ranking, start=1):
            fused[record.id] = fused.get(record.id, 0.0) + 1.0 / (k + rank)
            payloads.setdefault(record.id, record)
    merged = [
        ScoredRecord(id=record_id, score=score, payload=payloads[record_id].payload)
        for record_id, score in fused.items()
    ]
    merged.sort(key=lambda r: (-r.score, str(r.id)))
    return merged


class SemanticSearch:
    """Searches a vector collection and explains the hits in natural language.

    Hits are mapped back to domain entities with a caller-supplied async ``loader`` (for example
    ``session.get``), so this class has no dependency on a particular database layer.
    """

    def __init__(
        self,
        *,
        store: VectorStore,
        embedder: Embedder,
        generator: TextGenerator,
        options: AIOptions,
        init_prompt: str = DEFAULT_INIT_PROMPT,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._generator = generator
        self._options = options
        self._init_prompt = init_prompt

    async def semantic_search[TVector: VectorEntity, TEntity](  # noqa: PLR0913
        self,
        search_term: str,
        *,
        vector_type: type[TVector],
        loader: Callable[[UUID], Awaitable[TEntity | None]],
        take: int = 5,
        skip: int = 0,
        threshold: float | None = None,
        filters: VectorFilter | None = None,
    ) -> VectorSearchResult[TEntity]:
        """Find entities by embedding similarity to ``search_term``.

        Args:
            search_term: Text to search for.
            vector_type: Vector entity type; its name selects the collection.
            loader: Loads a domain entity by id, returning ``None`` when it no longer exists.
            take: Maximum number of hits.
            skip: Number of best hits to skip.
            threshold: Minimum similarity; falls back to ``AIOptions.search_threshold``.
            filters: Equality / any-of filters on payload fields.

        Returns:
            Matching entities, best first, with an explanation.
        """
        applied = self._options.resolve_search_threshold(threshold)
        collection = collection_name_for(vector_type)
        vector = await self._embed_query(search_term, collection, vector_type)
        hits = await self._store.search(
            collection,
            vector,
            limit=take,
            offset=skip,
            filters=filters,
            score_threshold=applied,
        )
        return await self._build_result(search_term, hits, loader, keywords=None)

    async def hybrid_search[TVector: VectorEntity, TEntity](  # noqa: PLR0913
        self,
        search_term: str,
        *,
        keywords: Sequence[str],
        vector_type: type[TVector],
        loader: Callable[[UUID], Awaitable[TEntity | None]],
        take: int = 5,
        skip: int = 0,
        threshold: float | None = None,
        filters: VectorFilter | None = None,
        full_text_field: str = "description",
    ) -> VectorSearchResult[TEntity]:
        """Find entities by combining embedding similarity and keyword matches.

        The vector ranking and the keyword ranking are merged with reciprocal rank fusion.
        ``threshold`` applies to the similarity of vector hits; keyword matches are always kept
        because they matched explicitly.

        Args:
            search_term: Text embedded for the similarity ranking.
            keywords: Terms matched against ``full_text_field``.
            vector_type: Vector entity type; its name selects the collection.
            loader: Loads a domain entity by id, returning ``None`` when it no longer exists.
            take: Maximum number of hits.
            skip: Number of best hits to skip.
            threshold: Minimum similarity; falls back to ``AIOptions.search_threshold``.
            filters: Equality / any-of filters on payload fields.
            full_text_field: Payload field searched by keywords.

        Returns:
            Matching entities, best first, with an explanation.
        """
        applied = self._options.resolve_search_threshold(threshold)
        collection = collection_name_for(vector_type)
        vector = await self._embed_query(search_term, collection, vector_type)
        candidates = take + skip
        dense = await self._store.search(
            collection,
            vector,
            limit=candidates,
            filters=filters,
            score_threshold=applied,
        )
        keyword_hits = await self._store.keyword_search(
            collection,
            keywords=keywords,
            field=full_text_field,
            limit=candidates,
            filters=filters,
        )
        fused = reciprocal_rank_fusion([dense, keyword_hits])[skip : skip + take]
        return await self._build_result(search_term, fused, loader, keywords=keywords)

    async def _embed_query[TVector: VectorEntity](
        self,
        search_term: str,
        collection: str,
        vector_type: type[TVector],
    ) -> list[float]:
        vector = await self._embedder.embed(search_term)
        await self._store.ensure_collection(
            collection,
            vector_size=len(vector),
            full_text_fields=vector_type.full_text_fields,
        )
        return vector

    async def _build_result[TEntity](
        self,
        search_term: str,
        hits: Sequence[ScoredRecord],
        loader: Callable[[UUID], Awaitable[TEntity | None]],
        *,
        keywords: Sequence[str] | None,
    ) -> VectorSearchResult[TEntity]:
        result = VectorSearchResult[TEntity](search=search_term)
        found_items: list[str] = []
        for hit in sorted(hits, key=lambda h: -h.score):
            item = await loader(hit.id)
            if item is None:
                continue
            result.data.append(item)
            serialized = to_json(item, fallback=str).decode()
            found_items.append(f"- {type(item).__name__} {len(result.data)}: \n {serialized}")

        if not result.data:
            return result

        lines = [f"User searched for: {search_term}"]
        if keywords is not None:
            lines.append(f"Search terms used to find matching items: {', '.join(keywords)}")
        lines += ["", "Matching items:", *found_items, "", _EXPLANATION_REQUEST]
        conversation = [
            ChatMessage(role="system", content=self._init_prompt),
            ChatMessage(role="system", content="\n".join(lines)),
        ]
        try:
            result.ai_explanation_message = await self._generator.generate(conversation)
        except Exception as ex:
            logger.exception("Could not generate the search explanation")
            result.ai_explanation_message = (
                f"Search completed, but explanation could not be generated: {ex}"
            )
        return result
