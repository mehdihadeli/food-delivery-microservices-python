"""Contract tests that run against every vector store implementation."""

from uuid import UUID

import pytest

from platform_vectordb import InMemoryVectorStore, VectorRecord, VectorStore

COLLECTION = "products"


async def _seed(store: VectorStore) -> None:
    await store.ensure_collection(COLLECTION, vector_size=3, full_text_fields=["description"])
    await store.upsert(
        COLLECTION,
        [
            VectorRecord(
                id=UUID(int=1),
                vector=[1.0, 0.0, 0.0],
                payload={"description": "red shoe", "category": "clothing"},
            ),
            VectorRecord(
                id=UUID(int=2),
                vector=[0.0, 1.0, 0.0],
                payload={"description": "blue hat", "category": "clothing"},
            ),
            VectorRecord(
                id=UUID(int=3),
                vector=[0.0, 0.0, 1.0],
                payload={"description": "red phone", "category": "electronics"},
            ),
        ],
    )


async def should_return_nearest_first_when_searching_by_vector(store: VectorStore) -> None:
    await _seed(store)

    hits = await store.search(COLLECTION, [1.0, 0.1, 0.0], limit=3)

    assert [h.id for h in hits][:2] == [UUID(int=1), UUID(int=2)]
    assert hits[0].score > hits[1].score
    assert hits[0].payload["description"] == "red shoe"


async def should_drop_weak_hits_when_threshold_is_set(store: VectorStore) -> None:
    await _seed(store)

    hits = await store.search(COLLECTION, [1.0, 0.0, 0.0], limit=3, score_threshold=0.5)

    assert [h.id for h in hits] == [UUID(int=1)]


async def should_page_results_when_offset_is_set(store: VectorStore) -> None:
    await _seed(store)

    hits = await store.search(COLLECTION, [1.0, 0.5, 0.0], limit=1, offset=1)

    assert [h.id for h in hits] == [UUID(int=2)]


async def should_apply_equality_and_any_of_filters_when_searching(store: VectorStore) -> None:
    await _seed(store)

    equal = await store.search(
        COLLECTION, [1.0, 1.0, 1.0], limit=3, filters={"category": "electronics"}
    )
    any_of = await store.search(
        COLLECTION,
        [1.0, 1.0, 1.0],
        limit=3,
        filters={"category": ["electronics", "clothing"]},
    )

    assert [h.id for h in equal] == [UUID(int=3)]
    assert len(any_of) == 3


async def should_rank_by_matched_keywords_when_searching_by_keyword(store: VectorStore) -> None:
    await _seed(store)

    hits = await store.keyword_search(
        COLLECTION,
        keywords=["red", "phone"],
        field="description",
        limit=5,
    )

    assert [h.id for h in hits] == [UUID(int=3), UUID(int=1)]


async def should_respect_filters_when_searching_by_keyword(store: VectorStore) -> None:
    await _seed(store)

    hits = await store.keyword_search(
        COLLECTION,
        keywords=["red"],
        field="description",
        limit=5,
        filters={"category": "clothing"},
    )

    assert [h.id for h in hits] == [UUID(int=1)]


async def should_return_nothing_when_keywords_are_blank(store: VectorStore) -> None:
    await _seed(store)

    hits = await store.keyword_search(COLLECTION, keywords=[" "], field="description", limit=5)

    assert hits == []


async def should_replace_record_when_upserting_same_id(store: VectorStore) -> None:
    await _seed(store)

    await store.upsert(
        COLLECTION,
        [
            VectorRecord(
                id=UUID(int=1), vector=[1.0, 0.0, 0.0], payload={"description": "green shoe"}
            )
        ],
    )

    assert await store.count(COLLECTION) == 3
    hits = await store.keyword_search(COLLECTION, keywords=["green"], field="description", limit=5)
    assert [h.id for h in hits] == [UUID(int=1)]


async def should_remove_records_when_deleting(store: VectorStore) -> None:
    await _seed(store)

    await store.delete(COLLECTION, [UUID(int=1), UUID(int=99)])

    assert await store.count(COLLECTION) == 2


async def should_ignore_empty_batches_when_upserting_or_deleting(store: VectorStore) -> None:
    await _seed(store)

    await store.upsert(COLLECTION, [])
    await store.delete(COLLECTION, [])

    assert await store.count(COLLECTION) == 3


async def should_keep_data_when_ensuring_an_existing_collection(store: VectorStore) -> None:
    await _seed(store)

    await store.ensure_collection(COLLECTION, vector_size=3)

    assert await store.count(COLLECTION) == 3


async def should_reject_wrong_dimension_when_upserting_into_memory_store() -> None:
    store = InMemoryVectorStore()
    await store.ensure_collection(COLLECTION, vector_size=3)

    with pytest.raises(ValueError, match="expected 3"):
        await store.upsert(COLLECTION, [VectorRecord(id=UUID(int=1), vector=[1.0])])


async def should_raise_when_collection_is_missing_in_memory_store() -> None:
    with pytest.raises(KeyError, match="does not exist"):
        await InMemoryVectorStore().count("missing")
