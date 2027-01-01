from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from food_delivery_contracts.identity.events import UserRegisteredV1, UserStateUpdatedV1
from food_delivery_contracts.identity.user_state import UserState

pytestmark = pytest.mark.unit


def _registered(**override: Any) -> UserRegisteredV1:
    fields: dict[str, Any] = {
        "identity_id": uuid4(),
        "email": "ada@example.com",
        "phone_number": "+14155552671",
        "user_name": "ada",
        "first_name": "Ada",
        "last_name": "Lovelace",
        "roles": ("user",),
    }
    return UserRegisteredV1(**(fields | override))


def should_name_the_states_when_listed() -> None:
    assert {state.value for state in UserState} == {"active", "locked"}


def should_expose_the_old_and_new_state_when_the_state_changes() -> None:
    user_id = uuid4()

    event = UserStateUpdatedV1(
        user_id=user_id, old_user_state=UserState.ACTIVE, new_user_state=UserState.LOCKED
    )

    assert (event.user_id, event.old_user_state, event.new_user_state) == (
        user_id,
        UserState.ACTIVE,
        UserState.LOCKED,
    )


def should_reject_the_event_when_the_state_user_id_is_empty() -> None:
    with pytest.raises(ValidationError):
        UserStateUpdatedV1(
            user_id=UUID(int=0), old_user_state=UserState.ACTIVE, new_user_state=UserState.LOCKED
        )


def should_leave_permissions_absent_when_a_user_registers_without_them() -> None:
    event = _registered()

    assert event.permissions is None
    assert event.roles == ("user",)


def should_expose_the_permissions_when_a_user_registers_with_them() -> None:
    assert _registered(permissions=("catalogs.read",)).permissions == ("catalogs.read",)


@pytest.mark.parametrize(
    "override",
    [
        {"identity_id": UUID(int=0)},
        {"email": ""},
        {"email": "nope"},
        {"phone_number": ""},
        {"user_name": " "},
        {"first_name": ""},
        {"last_name": " "},
    ],
)
def should_reject_the_event_when_a_registration_field_is_invalid(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _registered(**override)
