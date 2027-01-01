"""Document mapping: naming conventions, value conversion and filter value coercion."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID, uuid4

import pytest
from bson import Decimal128
from pydantic import BaseModel

from platform_core.exceptions import BadRequestException
from platform_persistence_mongo.codec import EntityCodec, collection_name_for, to_bson_value


class Status(Enum):
    ACTIVE = "active"
    RETIRED = "retired"


@dataclass
class Address:
    zip_code: str
    street_name: str | None = None


@dataclass
class Product:
    id: UUID
    product_name: str
    status: Status
    unit_price: Decimal
    released_on: date
    created_at: datetime
    address: Address
    previous_addresses: list[Address] = field(default_factory=list)
    attributes: dict[str, int] = field(default_factory=dict)
    tags: set[str] = field(default_factory=set)
    note: str | None = None


class Category(BaseModel):
    id: int
    display_name: str
    parent_id: int | None = None


def _product() -> Product:
    return Product(
        id=uuid4(),
        product_name="Tea",
        status=Status.ACTIVE,
        unit_price=Decimal("12.50"),
        released_on=date(2024, 3, 1),
        created_at=datetime(2024, 3, 1, 10, 30, tzinfo=UTC),
        address=Address(zip_code="12345", street_name="Main"),
        previous_addresses=[Address(zip_code="999")],
        attributes={"snake_case_key": 1},
        tags={"hot"},
    )


def should_store_id_as_underscore_id_and_camel_case_names_when_encoding() -> None:
    product = _product()

    document = EntityCodec(Product).to_document(product)

    assert document["_id"] == product.id
    assert "id" not in document
    assert document["productName"] == "Tea"
    assert document["address"] == {"zipCode": "12345", "streetName": "Main"}
    assert document["previousAddresses"] == [{"zipCode": "999", "streetName": None}]


def should_keep_dictionary_keys_untouched_when_encoding() -> None:
    document = EntityCodec(Product).to_document(_product())

    assert document["attributes"] == {"snake_case_key": 1}


def should_store_enums_as_values_and_decimals_as_decimal128_when_encoding() -> None:
    document = EntityCodec(Product).to_document(_product())

    assert document["status"] == "active"
    assert document["unitPrice"] == Decimal128("12.50")
    assert document["tags"] == ["hot"]


def should_store_dates_as_midnight_utc_when_encoding() -> None:
    document = EntityCodec(Product).to_document(_product())

    assert document["releasedOn"] == datetime(2024, 3, 1, tzinfo=UTC)


def should_restore_the_entity_when_decoding_its_document() -> None:
    codec = EntityCodec(Product)
    product = _product()

    restored = codec.from_document(codec.to_document(product))

    assert restored == product


def should_ignore_unknown_elements_when_decoding() -> None:
    codec = EntityCodec(Category)
    document = {"_id": 1, "displayName": "Tea", "parentId": None, "legacyField": "x"}

    restored = codec.from_document(document)

    assert restored == Category(id=1, display_name="Tea")


def should_round_trip_pydantic_models_when_using_the_codec() -> None:
    codec = EntityCodec(Category)
    category = Category(id=7, display_name="Snacks", parent_id=1)

    document = codec.to_document(category)

    assert document == {"_id": 7, "displayName": "Snacks", "parentId": 1}
    assert codec.from_document(document) == category


def should_use_another_identity_field_when_id_field_is_given() -> None:
    @dataclass
    class Tag:
        code: str
        label: str

    document = EntityCodec(Tag, id_field="code").to_document(Tag(code="a", label="A"))

    assert document == {"_id": "a", "label": "A"}


def should_reject_types_that_are_not_models_when_creating_a_codec() -> None:
    with pytest.raises(TypeError, match="dataclass or a pydantic model"):
        EntityCodec(dict)


def should_reject_missing_identity_field_when_creating_a_codec() -> None:
    with pytest.raises(TypeError, match="no field named 'id'"):
        EntityCodec(Address)


@pytest.mark.parametrize(
    ("entity_type", "expected"),
    [
        (Product, "products"),
        (Category, "categories"),
        (Address, "addresses"),
    ],
)
def should_pluralize_snake_case_type_names_when_naming_collections(
    entity_type: type, expected: str
) -> None:
    assert collection_name_for(entity_type) == expected


def should_pluralize_the_last_word_when_the_type_name_has_several_words() -> None:
    class OrderItem:
        pass

    assert collection_name_for(OrderItem) == "order_items"


@pytest.mark.parametrize(
    ("field_name", "text", "expected"),
    [
        ("unit_price", "10.5", Decimal128("10.5")),
        ("status", "retired", "retired"),
        ("released_on", "2024-03-01", datetime(2024, 3, 1, tzinfo=UTC)),
        ("product_name", "Tea", "Tea"),
    ],
)
def should_convert_text_to_the_field_type_when_coercing_filter_values(
    field_name: str, text: str, expected: object
) -> None:
    assert EntityCodec(Product).coerce(field_name, text) == expected


def should_convert_text_to_uuid_when_coercing_an_id_filter_value() -> None:
    identifier = uuid4()

    assert EntityCodec(Product).coerce("id", str(identifier)) == identifier


def should_reject_values_that_do_not_fit_when_coercing() -> None:
    with pytest.raises(BadRequestException, match="not valid for field 'unit_price'"):
        EntityCodec(Product).coerce("unit_price", "cheap")


def should_reject_unknown_fields_when_looking_up_a_field() -> None:
    with pytest.raises(BadRequestException, match="Unknown field 'nope'"):
        EntityCodec(Product).field("nope")


def should_report_text_fields_when_checking_for_text_matching() -> None:
    codec = EntityCodec(Product)

    assert codec.is_text("product_name") is True
    assert codec.is_text("note") is True
    assert codec.is_text("unit_price") is False


def should_convert_nested_values_when_converting_to_bson() -> None:
    result = to_bson_value({"a": [Status.ACTIVE, Decimal(1)], "b": (1, 2)})

    assert result == {"a": ["active", Decimal128("1")], "b": [1, 2]}
