import json
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from food_delivery_contracts import WIRE_NAMES, register_contracts
from food_delivery_contracts.catalogs.events import (
    ProductCreatedV1,
    ProductStockDebitedV1,
    ProductStockReplenishedV1,
    ProductUpdatedV1,
    SupplierCreatedV1,
    SupplierDeletedV1,
    SupplierUpdatedV1,
)
from food_delivery_contracts.customers.events import (
    CustomerCreatedV1,
    CustomerUpdatedV1,
    RestockSubscriptionCreatedV1,
)
from food_delivery_contracts.identity.events import UserRegisteredV1, UserStateUpdatedV1
from food_delivery_contracts.identity.user_state import UserState
from platform_core.type_mapper import TypeMapper, default_type_mapper
from platform_serialization.errors import SerializationException
from platform_serialization.serializers import JsonSerializer

pytestmark = pytest.mark.unit

_EVENTS: list[Any] = [
    ProductCreatedV1(id=1, name="Pizza", category_id=2, category_name="Food", stock=5),
    ProductUpdatedV1(id=1, name="Pizza", category_id=2, category_name="Food", stock=0),
    ProductStockDebitedV1(product_id=1, new_stock=0, debited_quantity=5),
    ProductStockReplenishedV1(product_id=1, new_stock=8, replenished_quantity=3),
    SupplierCreatedV1(id=7, name="Acme"),
    SupplierUpdatedV1(id=7, name="Acme 2"),
    SupplierDeletedV1(id=7),
    CustomerCreatedV1(customer_id=4),
    CustomerUpdatedV1(
        id=4,
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.com",
        phone_number="+14155552671",
        identity_id=uuid4(),
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        birth_date=date(1990, 5, 1),
        nationality="GB",
        address="1 Main St",
    ),
    RestockSubscriptionCreatedV1(customer_id=4, email="a@b.co"),
    UserRegisteredV1(
        identity_id=uuid4(),
        email="ada@example.com",
        phone_number="+14155552671",
        user_name="ada",
        first_name="Ada",
        last_name="Lovelace",
        roles=("user",),
        permissions=("catalogs.read",),
    ),
    UserStateUpdatedV1(
        user_id=uuid4(), old_user_state=UserState.ACTIVE, new_user_state=UserState.LOCKED
    ),
]


@pytest.mark.parametrize("event", _EVENTS, ids=lambda event: type(event).__name__)
def should_equal_the_original_when_an_event_is_serialized_and_deserialized(event: Any) -> None:
    serializer = JsonSerializer()

    assert serializer.deserialize(serializer.serialize(event), type(event)) == event


def should_serialize_snake_case_fields_when_an_event_is_written() -> None:
    event = ProductStockDebitedV1(product_id=1, new_stock=0, debited_quantity=5)

    payload = json.loads(JsonSerializer().serialize(event))

    assert payload["product_id"] == 1
    assert payload["new_stock"] == 0
    assert payload["debited_quantity"] == 5
    assert {"message_id", "created"} <= payload.keys()


def should_reject_the_payload_when_a_deserialized_event_is_invalid() -> None:
    payload = b'{"id": 0, "name": "x", "category_id": 1, "category_name": "c", "stock": 1}'

    with pytest.raises(SerializationException):
        JsonSerializer().deserialize(payload, ProductCreatedV1)


def should_cover_every_event_when_wire_names_are_listed() -> None:
    assert {type(event) for event in _EVENTS} == set(WIRE_NAMES)


def should_use_stable_versioned_names_when_wire_names_are_listed() -> None:
    assert WIRE_NAMES[ProductCreatedV1] == "catalogs.product-created.v1"
    assert all(name.endswith(".v1") for name in WIRE_NAMES.values())
    assert len(set(WIRE_NAMES.values())) == len(WIRE_NAMES)


def should_resolve_names_from_the_default_mapper_when_the_package_is_imported() -> None:
    assert default_type_mapper.type_of("catalogs.product-created.v1") is ProductCreatedV1
    assert default_type_mapper.name_of(SupplierDeletedV1) == "catalogs.supplier-deleted.v1"


def should_register_every_event_when_a_custom_mapper_is_used() -> None:
    mapper = TypeMapper()

    register_contracts(mapper)

    assert all(mapper.name_of(event_type) == name for event_type, name in WIRE_NAMES.items())
