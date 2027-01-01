"""Specification translation, checked against mongomock's evaluation of the filters."""

from dataclasses import dataclass
from typing import Any

import mongomock
import pytest

from platform_abstractions.specification import Comparison, Field, Operator, Sort
from platform_core.exceptions import BadRequestException
from platform_persistence_mongo.codec import EntityCodec
from platform_persistence_mongo.query import build_filter, build_sort


@dataclass
class Item:
    id: int
    display_name: str
    price: float
    quantity: int
    note: str | None = None


CODEC = EntityCodec(Item)
ITEMS = [
    Item(1, "Green tea", 5.0, 10),
    Item(2, "Black tea", 8.0, 0, "strong"),
    Item(3, "Coffee (dark)", 12.0, 4),
    Item(4, "Tea.Time", 3.0, 7, "light"),
]


def _ids(criteria: Any) -> list[int]:
    collection = mongomock.MongoClient().db.items
    collection.insert_many([CODEC.to_document(item) for item in ITEMS])
    found = collection.find(build_filter(CODEC, criteria), sort=[("_id", 1)])
    return [document["_id"] for document in found]


def should_match_everything_when_there_are_no_criteria() -> None:
    assert build_filter(CODEC, None) == {}
    assert _ids(None) == [1, 2, 3, 4]


def should_use_the_document_element_names_when_building_a_filter() -> None:
    assert build_filter(CODEC, Field("display_name").eq("Coffee")) == {
        "displayName": {"$eq": "Coffee"}
    }
    assert build_filter(CODEC, Field("id").eq(3)) == {"_id": {"$eq": 3}}


@pytest.mark.parametrize(
    ("criteria", "expected"),
    [
        (Field("quantity").eq(0), [2]),
        (Field("quantity").ne(0), [1, 3, 4]),
        (Field("quantity").gt(4), [1, 4]),
        (Field("quantity").ge(4), [1, 3, 4]),
        (Field("quantity").lt(4), [2]),
        (Field("quantity").le(4), [2, 3]),
        (Field("quantity").is_in([0, 4]), [2, 3]),
        (Field("quantity").not_in([0, 4]), [1, 4]),
        (Field("note").is_null(), [1, 3]),
        (Field("note").is_not_null(), [2, 4]),
    ],
)
def should_select_the_matching_documents_when_comparing(
    criteria: Any,
    expected: list[int],
) -> None:
    assert _ids(criteria) == expected


def should_convert_text_values_to_the_field_type_when_comparing() -> None:
    assert _ids(Field("quantity").ge("7")) == [1, 4]


@pytest.mark.parametrize(
    ("criteria", "expected"),
    [
        (Field("display_name").contains("tea"), [1, 2]),
        (Field("display_name").contains("Black"), [2]),
        (Field("display_name").starts_with("Green"), [1]),
        (Field("display_name").ends_with("(dark)"), [3]),
        (Field("display_name").contains("."), [4]),
        (Field("display_name").contains("(dark)"), [3]),
    ],
)
def should_match_literal_text_when_using_text_operators(
    criteria: Any,
    expected: list[int],
) -> None:
    assert _ids(criteria) == expected


def should_not_treat_wildcards_as_patterns_when_matching_text() -> None:
    assert _ids(Field("display_name").contains(".*")) == []
    assert _ids(Field("display_name").starts_with("^")) == []


def should_combine_conditions_when_using_and_or_not() -> None:
    cheap = Field("price").lt(6.0)
    in_stock = Field("quantity").gt(0)

    assert _ids(cheap & in_stock) == [1, 4]
    assert _ids(cheap | Field("id").eq(3)) == [1, 3, 4]
    assert _ids(~cheap) == [2, 3]


def should_compare_numbers_numerically_when_filtering_prices() -> None:
    assert _ids(Field("price").gt("7")) == [2, 3]


def should_reject_unknown_fields_when_building_a_filter() -> None:
    with pytest.raises(BadRequestException, match="Unknown field 'colour'"):
        build_filter(CODEC, Field("colour").eq("red"))


def should_reject_text_operators_on_non_text_fields() -> None:
    with pytest.raises(BadRequestException, match="Text matching is not supported"):
        build_filter(CODEC, Field("quantity").contains("1"))


def should_reject_ordering_comparisons_with_null() -> None:
    with pytest.raises(BadRequestException, match="cannot be compared with null"):
        build_filter(CODEC, Field("quantity").gt(None))


def should_reject_a_scalar_when_a_list_is_required() -> None:
    with pytest.raises(BadRequestException, match="needs a list of values"):
        build_filter(CODEC, Comparison("quantity", Operator.IN, 5))


def should_end_every_sort_with_the_identity_when_building_a_sort() -> None:
    sort = build_sort(CODEC, (Sort("price", descending=True), Sort("display_name")))

    assert sort == [("price", -1), ("displayName", 1), ("_id", 1)]


def should_not_repeat_the_identity_when_it_is_already_sorted() -> None:
    assert build_sort(CODEC, (Sort("id", descending=True),)) == [("_id", -1)]


def should_sort_by_identity_only_when_no_sort_is_requested() -> None:
    assert build_sort(CODEC, ()) == [("_id", 1)]


def should_reject_unknown_fields_when_building_a_sort() -> None:
    with pytest.raises(BadRequestException, match="Unknown field 'colour'"):
        build_sort(CODEC, (Sort("colour"),))
