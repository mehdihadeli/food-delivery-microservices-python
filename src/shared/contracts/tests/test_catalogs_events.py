from collections.abc import Callable
from dataclasses import FrozenInstanceError
from typing import Any

import pytest
from pydantic import ValidationError

from food_delivery_contracts.catalogs.events import (
    ProductCreatedV1,
    ProductStockDebitedV1,
    ProductStockReplenishedV1,
    ProductUpdatedV1,
    SupplierCreatedV1,
    SupplierDeletedV1,
    SupplierUpdatedV1,
)

pytestmark = pytest.mark.unit

_PRODUCT: dict[str, Any] = {
    "id": 1,
    "name": "Pizza",
    "category_id": 2,
    "category_name": "Food",
    "stock": 5,
}


@pytest.mark.parametrize("event_type", [ProductCreatedV1, ProductUpdatedV1])
def should_expose_each_field_and_carry_an_id_and_time_when_a_product_event_is_built(
    event_type: Callable[..., Any],
) -> None:
    event = event_type(**_PRODUCT)

    assert (event.id, event.name, event.category_id, event.category_name, event.stock) == (
        1,
        "Pizza",
        2,
        "Food",
        5,
    )
    assert event.message_id
    assert event.created.tzinfo is not None


@pytest.mark.parametrize("event_type", [ProductCreatedV1, ProductUpdatedV1])
@pytest.mark.parametrize(
    "override",
    [
        {"id": 0},
        {"id": -1},
        {"name": ""},
        {"name": "   "},
        {"category_id": 0},
        {"category_name": " "},
        {"stock": -1},
    ],
)
def should_reject_the_event_when_a_product_field_is_invalid(
    event_type: Callable[..., Any], override: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError):
        event_type(**{**_PRODUCT, **override})


@pytest.mark.parametrize("event_type", [ProductCreatedV1, ProductUpdatedV1])
def should_accept_zero_stock_when_a_product_event_is_built(
    event_type: Callable[..., Any],
) -> None:
    assert event_type(**{**_PRODUCT, "stock": 0}).stock == 0


def should_accept_zero_new_stock_when_stock_is_debited_to_zero() -> None:
    event = ProductStockDebitedV1(product_id=1, new_stock=0, debited_quantity=3)

    assert (event.product_id, event.new_stock, event.debited_quantity) == (1, 0, 3)


def should_expose_the_fields_when_stock_is_replenished() -> None:
    event = ProductStockReplenishedV1(product_id=1, new_stock=8, replenished_quantity=3)

    assert (event.product_id, event.new_stock, event.replenished_quantity) == (1, 8, 3)


@pytest.mark.parametrize(
    "override",
    [{"product_id": 0}, {"new_stock": -1}, {"debited_quantity": 0}, {"debited_quantity": -2}],
)
def should_reject_the_event_when_a_debit_field_is_invalid(override: dict[str, Any]) -> None:
    fields: dict[str, Any] = {"product_id": 1, "new_stock": 1, "debited_quantity": 1} | override

    with pytest.raises(ValidationError):
        ProductStockDebitedV1(**fields)


@pytest.mark.parametrize(
    "override",
    [{"product_id": 0}, {"new_stock": -1}, {"replenished_quantity": 0}],
)
def should_reject_the_event_when_a_replenish_field_is_invalid(override: dict[str, Any]) -> None:
    fields: dict[str, Any] = {"product_id": 1, "new_stock": 1, "replenished_quantity": 1} | override

    with pytest.raises(ValidationError):
        ProductStockReplenishedV1(**fields)


@pytest.mark.parametrize("event_type", [SupplierCreatedV1, SupplierUpdatedV1])
def should_expose_id_and_name_when_a_supplier_event_is_built(
    event_type: Callable[..., Any],
) -> None:
    event = event_type(id=7, name="Acme")

    assert (event.id, event.name) == (7, "Acme")


@pytest.mark.parametrize("event_type", [SupplierCreatedV1, SupplierUpdatedV1])
@pytest.mark.parametrize("override", [{"id": 0}, {"name": " "}])
def should_reject_the_event_when_a_supplier_field_is_invalid(
    event_type: Callable[..., Any], override: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError):
        event_type(**({"id": 7, "name": "Acme"} | override))


def should_expose_the_id_when_a_supplier_is_deleted() -> None:
    assert SupplierDeletedV1(id=7).id == 7


def should_reject_the_event_when_the_deleted_supplier_id_is_not_positive() -> None:
    with pytest.raises(ValidationError):
        SupplierDeletedV1(id=0)


def should_be_immutable_when_an_event_is_built() -> None:
    event = SupplierDeletedV1(id=7)

    with pytest.raises(FrozenInstanceError):
        setattr(event, "id", 8)  # noqa: B010 - attribute assignment would not type-check
