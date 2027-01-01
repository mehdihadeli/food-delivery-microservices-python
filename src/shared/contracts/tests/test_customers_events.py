from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from food_delivery_contracts.customers.events import (
    CustomerCreatedV1,
    CustomerUpdatedV1,
    RestockSubscriptionCreatedV1,
)

pytestmark = pytest.mark.unit


def _customer(**override: Any) -> CustomerUpdatedV1:
    fields: dict[str, Any] = {
        "id": 1,
        "first_name": "Ada",
        "last_name": "Lovelace",
        "email": "ada@example.com",
        "phone_number": "+14155552671",
        "identity_id": uuid4(),
        "created_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    return CustomerUpdatedV1(**(fields | override))


def should_expose_the_customer_id_when_a_customer_is_created() -> None:
    assert CustomerCreatedV1(customer_id=4).customer_id == 4


def should_reject_the_event_when_the_customer_id_is_not_positive() -> None:
    with pytest.raises(ValidationError):
        CustomerCreatedV1(customer_id=0)


def should_leave_the_optional_fields_absent_when_a_customer_update_omits_them() -> None:
    event = _customer()

    assert event.birth_date is None
    assert event.nationality is None
    assert event.address is None


def should_expose_the_optional_fields_when_a_customer_update_includes_them() -> None:
    event = _customer(birth_date=date(1990, 5, 1), nationality="GB", address="1 Main St")

    assert (event.birth_date, event.nationality, event.address) == (
        date(1990, 5, 1),
        "GB",
        "1 Main St",
    )


@pytest.mark.parametrize(
    "override",
    [
        {"id": 0},
        {"first_name": " "},
        {"last_name": ""},
        {"email": ""},
        {"email": "not-an-email"},
        {"phone_number": " "},
        {"identity_id": UUID(int=0)},
    ],
)
def should_reject_the_event_when_a_customer_field_is_invalid(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _customer(**override)


def should_allow_a_missing_email_when_a_restock_subscription_is_created() -> None:
    event = RestockSubscriptionCreatedV1(customer_id=3)

    assert event.customer_id == 3
    assert event.email is None


def should_expose_the_email_when_a_restock_subscription_has_one() -> None:
    assert RestockSubscriptionCreatedV1(customer_id=3, email="a@b.co").email == "a@b.co"
