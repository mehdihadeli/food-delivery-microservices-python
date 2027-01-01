"""Tests for ingestion and AI-explained search."""

import logging
from uuid import UUID

import pytest

from platform_ai import AIConfigurationError, AIOptions
from platform_vectordb import (
    NO_MATCH_MESSAGE,
    DataIngestor,
    SemanticSearch,
    VectorStore,
)


@pytest.fixture
def ingestor(store, embedder, product_vector_type) -> DataIngestor:
    return DataIngestor(store=store, embedder=embedder, entity_type=product_vector_type)


@pytest.fixture
def search(store, embedder, generator, ai_options) -> SemanticSearch:
    return SemanticSearch(store=store, embedder=embedder, generator=generator, options=ai_options)


@pytest.fixture
def catalog() -> dict[UUID, dict[str, str]]:
    """Stands in for the database that owns the domain entities."""
    return {
        UUID(int=1): {"name": "Red Shoe"},
        UUID(int=2): {"name": "Blue Hat"},
        UUID(int=3): {"name": "Red Phone"},
    }


@pytest.fixture
async def seeded(ingestor, make_product) -> None:
    await ingestor.ingest_many(
        [
            make_product(1, "red shoe"),
            make_product(2, "blue hat"),
            make_product(3, "red phone", category="electronics"),
        ]
    )


@pytest.fixture
def loader(catalog):
    async def load(id_: UUID) -> dict[str, str] | None:
        return catalog.get(id_)

    return load


async def should_name_collection_after_entity_type_when_creating_ingestor(ingestor) -> None:
    assert ingestor.collection == "product_vector"


async def should_embed_description_once_when_ingesting_many(
    ingestor,
    embedder,
    store: VectorStore,
    make_product,
) -> None:
    await ingestor.ingest_many([make_product(1, "red shoe"), make_product(2, "blue hat")])

    assert embedder.calls == ["red shoe", "blue hat"]
    assert await store.count("product_vector") == 2


async def should_store_payload_without_vector_when_ingesting(
    ingestor,
    store: VectorStore,
    make_product,
) -> None:
    await ingestor.ingest(make_product(1, "red shoe"))

    hits = await store.search("product_vector", [1.0, 0, 1.0, 0, 0, 0], limit=1)
    assert hits[0].payload["category"] == "clothing"
    assert "vector" not in hits[0].payload


async def should_do_nothing_when_ingesting_no_entities(ingestor, embedder) -> None:
    await ingestor.ingest_many([])

    assert embedder.calls == []


async def should_remove_record_when_deleting_entity(
    ingestor,
    store: VectorStore,
    make_product,
) -> None:
    product = make_product(1, "red shoe")
    await ingestor.ingest(product)

    await ingestor.delete(product)

    assert await store.count("product_vector") == 0


async def should_return_best_match_first_when_searching_semantically(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
    generator,
) -> None:
    result = await search.semantic_search(
        "red shoe",
        vector_type=product_vector_type,
        loader=loader,
        threshold=0.5,
    )

    assert result.search == "red shoe"
    assert result.data[0] == {"name": "Red Shoe"}
    assert result.ai_explanation_message == "Here is why these match."
    prompt = generator.conversations[0][1].content
    assert "User searched for: red shoe" in prompt
    assert "- dict 1:" in prompt
    assert "Red Shoe" in prompt


async def should_return_no_match_message_when_nothing_reaches_threshold(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
    generator,
) -> None:
    result = await search.semantic_search(
        "laptop",
        vector_type=product_vector_type,
        loader=loader,
        threshold=0.9,
    )

    assert result.data == []
    assert result.ai_explanation_message == NO_MATCH_MESSAGE
    assert generator.conversations == []


async def should_use_default_threshold_when_none_is_passed(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
) -> None:
    result = await search.semantic_search(
        "blue hat", vector_type=product_vector_type, loader=loader
    )

    assert result.data == [{"name": "Blue Hat"}]


async def should_raise_when_no_threshold_is_configured(
    store,
    embedder,
    generator,
    loader,
    product_vector_type,
) -> None:
    search = SemanticSearch(
        store=store,
        embedder=embedder,
        generator=generator,
        options=AIOptions(search_threshold=None),
    )

    with pytest.raises(AIConfigurationError):
        await search.semantic_search("x", vector_type=product_vector_type, loader=loader)


async def should_filter_by_payload_when_searching_semantically(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
) -> None:
    result = await search.semantic_search(
        "red",
        vector_type=product_vector_type,
        loader=loader,
        threshold=0.1,
        filters={"category": "electronics"},
    )

    assert result.data == [{"name": "Red Phone"}]


async def should_skip_hits_when_entity_no_longer_exists(
    seeded,
    search: SemanticSearch,
    catalog,
    loader,
    product_vector_type,
) -> None:
    del catalog[UUID(int=1)]

    result = await search.semantic_search(
        "red shoe",
        vector_type=product_vector_type,
        loader=loader,
        threshold=0.5,
    )

    assert {"name": "Red Shoe"} not in result.data


async def should_page_results_when_taking_and_skipping(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
) -> None:
    first = await search.semantic_search(
        "red", vector_type=product_vector_type, loader=loader, threshold=0.1, take=1
    )
    second = await search.semantic_search(
        "red", vector_type=product_vector_type, loader=loader, threshold=0.1, take=1, skip=1
    )

    assert len(first.data) == len(second.data) == 1
    assert first.data != second.data


async def should_report_failure_in_message_when_explanation_cannot_be_generated(  # noqa: PLR0917
    seeded,
    search: SemanticSearch,
    generator,
    loader,
    product_vector_type,
    caplog: pytest.LogCaptureFixture,
) -> None:
    generator.error = RuntimeError("model offline")

    with caplog.at_level(logging.ERROR):
        result = await search.semantic_search(
            "red shoe", vector_type=product_vector_type, loader=loader, threshold=0.5
        )

    assert result.data
    assert (
        result.ai_explanation_message
        == "Search completed, but explanation could not be generated: model offline"
    )
    assert "Could not generate the search explanation" in caplog.text


async def should_combine_keyword_and_vector_hits_when_searching_hybrid(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
    generator,
) -> None:
    result = await search.hybrid_search(
        "blue",
        keywords=["phone"],
        vector_type=product_vector_type,
        loader=loader,
        threshold=0.5,
    )

    assert {"name": "Blue Hat"} in result.data
    assert {"name": "Red Phone"} in result.data
    assert (
        "Search terms used to find matching items: phone" in generator.conversations[0][1].content
    )


async def should_rank_documents_found_by_both_rankings_first_when_searching_hybrid(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
) -> None:
    result = await search.hybrid_search(
        "red phone",
        keywords=["phone"],
        vector_type=product_vector_type,
        loader=loader,
        threshold=0.5,
    )

    assert result.data[0] == {"name": "Red Phone"}


async def should_return_no_match_message_when_hybrid_search_finds_nothing(
    seeded,
    search: SemanticSearch,
    loader,
    product_vector_type,
) -> None:
    result = await search.hybrid_search(
        "laptop",
        keywords=["laptop"],
        vector_type=product_vector_type,
        loader=loader,
        threshold=0.9,
    )

    assert result.data == []
    assert result.ai_explanation_message == NO_MATCH_MESSAGE
