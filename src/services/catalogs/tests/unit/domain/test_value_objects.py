"""Value objects reject invalid values and compare by value."""

import dataclasses
from decimal import Decimal

import pytest

from catalogs.brands.models.value_objects import BrandId, BrandName
from catalogs.categories.models.value_objects import (
    CategoryCode,
    CategoryDescription,
    CategoryId,
    CategoryImageUrl,
    CategoryName,
)
from catalogs.products.exceptions import MaxStockThresholdReachedException
from catalogs.products.models.value_objects import (
    Dimensions,
    ImageUrl,
    Price,
    ProductDescription,
    ProductId,
    ProductInformation,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.shared.exceptions import InvalidValueException
from catalogs.suppliers.models.value_objects import SupplierId, SupplierName

pytestmark = pytest.mark.unit

TEXT_TYPES = [
    BrandName,
    CategoryName,
    CategoryCode,
    CategoryDescription,
    CategoryImageUrl,
    SupplierName,
    ProductName,
    ProductSize,
    ProductDescription,
    ImageUrl,
]
ID_TYPES = [BrandId, CategoryId, SupplierId, ProductId]


@pytest.mark.parametrize("text_type", TEXT_TYPES)
@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def should_reject_text_when_value_is_blank(text_type: type, value: str) -> None:
    with pytest.raises(InvalidValueException):
        text_type(value)


@pytest.mark.parametrize("text_type", TEXT_TYPES)
def should_reject_text_when_value_is_none(text_type: type) -> None:
    with pytest.raises(InvalidValueException):
        text_type(None)


@pytest.mark.parametrize("text_type", TEXT_TYPES)
def should_keep_text_when_value_is_valid(text_type: type) -> None:
    assert str(text_type("Green tea")) == "Green tea"


@pytest.mark.parametrize("id_type", ID_TYPES)
@pytest.mark.parametrize("value", [0, -1, True])
def should_reject_id_when_value_is_not_positive(id_type: type, value: int) -> None:
    with pytest.raises(InvalidValueException):
        id_type(value)


@pytest.mark.parametrize("id_type", ID_TYPES)
def should_convert_id_to_int_when_value_is_valid(id_type: type) -> None:
    assert int(id_type(5)) == 5
    assert str(id_type(5)) == "5"


def should_not_equal_ids_when_aggregates_differ() -> None:
    assert BrandId(1) == BrandId(1)
    assert BrandId(1) != CategoryId(1)


def should_be_immutable_when_value_object_is_created() -> None:
    price = Price(Decimal(5))
    with pytest.raises(dataclasses.FrozenInstanceError):
        price.value = Decimal(6)  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize("value", [Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity")])
def should_reject_price_when_amount_is_not_a_positive_number(value: Decimal) -> None:
    with pytest.raises(InvalidValueException):
        Price(value)


def should_reject_price_when_value_is_not_a_decimal() -> None:
    with pytest.raises(InvalidValueException):
        Price(5)  # ty: ignore[invalid-argument-type]


@pytest.mark.parametrize(("raw", "expected"), [(5, Decimal(5)), ("9.99", Decimal("9.99"))])
def should_build_price_when_value_is_numeric(raw: int | str, expected: Decimal) -> None:
    assert Price.of(raw).value == expected


@pytest.mark.parametrize("raw", ["abc", "0", "-3"])
def should_reject_price_when_text_is_not_a_positive_number(raw: str) -> None:
    with pytest.raises(InvalidValueException):
        Price.of(raw)


@pytest.mark.parametrize(
    ("width", "height", "depth"), [(0, 1, 1), (1, 0, 1), (1, 1, 0), (-1, 1, 1)]
)
def should_reject_dimensions_when_a_side_is_not_positive(
    width: int, height: int, depth: int
) -> None:
    with pytest.raises(InvalidValueException):
        Dimensions(width=width, height=height, depth=depth)


@pytest.mark.parametrize(("title", "content"), [("", "text"), ("title", " "), ("", "")])
def should_reject_information_when_a_part_is_blank(title: str, content: str) -> None:
    with pytest.raises(InvalidValueException):
        ProductInformation(title=title, content=content)


def should_allow_stock_when_available_is_zero() -> None:
    stock = Stock(available=0, restock_threshold=1, max_threshold=10)

    assert stock.available == 0
    assert stock.at_or_below_restock_threshold


def should_reject_stock_when_available_exceeds_maximum() -> None:
    with pytest.raises(MaxStockThresholdReachedException):
        Stock(available=30, restock_threshold=5, max_threshold=20)


@pytest.mark.parametrize(
    ("available", "restock", "maximum"),
    [(-1, 1, 10), (1, 0, 10), (1, 1, 0), (1, 11, 10), (1, -1, 10)],
)
def should_reject_stock_when_thresholds_are_inconsistent(
    available: int, restock: int, maximum: int
) -> None:
    with pytest.raises(InvalidValueException):
        Stock(available=available, restock_threshold=restock, max_threshold=maximum)


@pytest.mark.parametrize("raw", ["1.234", "0.001", "10000000000000000"])
def should_reject_price_when_precision_does_not_fit_the_column(raw: str) -> None:
    with pytest.raises(InvalidValueException):
        Price.of(raw)


def should_accept_price_when_it_has_two_decimal_places() -> None:
    assert Price.of("9999999999999999.99").value == Decimal("9999999999999999.99")
