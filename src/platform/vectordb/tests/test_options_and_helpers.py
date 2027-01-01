"""Tests for settings, entity naming, and pure helpers."""

from uuid import UUID

import pytest
from pydantic import SecretStr

from platform_vectordb import (
    ScoredRecord,
    VectorEntity,
    VectorStoreOptions,
    collection_name_for,
    keyword_score,
    matches_filters,
    reciprocal_rank_fusion,
)


class ProductVector(VectorEntity):
    pass


class HTTPServerVector(VectorEntity):
    pass


def should_convert_entity_name_to_snake_case_when_naming_a_collection() -> None:
    assert collection_name_for(ProductVector) == "product_vector"
    assert collection_name_for(HTTPServerVector) == "http_server_vector"


def should_use_defaults_when_no_environment_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VECTOR_STORE_HOST", raising=False)

    options = VectorStoreOptions()

    assert options.host == "localhost"
    assert options.port == 6334
    assert options.api_key is None
    assert options.use_https is False


def should_read_environment_variables_when_prefixed_with_vector_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VECTOR_STORE_HOST", "qdrant.internal")
    monkeypatch.setenv("VECTOR_STORE_API_KEY", "secret")
    monkeypatch.setenv("VECTOR_STORE_USE_HTTPS", "true")

    options = VectorStoreOptions()

    assert options.host == "qdrant.internal"
    assert options.api_key == SecretStr("secret")
    assert options.use_https is True


def should_default_vector_to_empty_list_when_entity_is_created() -> None:
    entity = ProductVector(id=UUID(int=1))

    assert entity.vector == []
    assert entity.description is None


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (None, True),
        ({}, True),
        ({"category": "shoes"}, True),
        ({"category": "hats"}, False),
        ({"category": ["hats", "shoes"]}, True),
        ({"category": ["hats"]}, False),
        ({"category": "shoes", "price": 1}, False),
        ({"missing": "x"}, False),
    ],
)
def should_match_equality_and_any_of_filters_when_checking_payload(
    filters: dict[str, object] | None,
    expected: bool,  # noqa: FBT001
) -> None:
    payload = {"category": "shoes", "price": 2}

    assert matches_filters(payload, filters) is expected


def should_count_keywords_ignoring_case_when_scoring_text() -> None:
    assert keyword_score("Red SHOE", ["red", "shoe", "hat"]) == 2.0
    assert keyword_score(None, ["red"]) == 0.0
    assert keyword_score("red", ["", "  "]) == 0.0


def should_rank_shared_hits_first_when_fusing_rankings() -> None:
    a, b, c = (UUID(int=i) for i in (1, 2, 3))
    dense = [ScoredRecord(id=a, score=0.9), ScoredRecord(id=b, score=0.8)]
    keyword = [ScoredRecord(id=b, score=2.0), ScoredRecord(id=c, score=1.0)]

    fused = reciprocal_rank_fusion([dense, keyword])

    assert [r.id for r in fused] == [b, a, c]
    assert fused[0].score == pytest.approx(1 / 62 + 1 / 61)


def should_return_empty_list_when_fusing_nothing() -> None:
    assert reciprocal_rank_fusion([]) == []
