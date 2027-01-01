"""Identity integration events (wire names are listed in `WIRE_NAMES`)."""

from pydantic.dataclasses import dataclass

from food_delivery_contracts.identity.user_state import UserState
from food_delivery_contracts.types import EmailAddress, IdentityId, NonBlankStr
from platform_core.events import IntegrationEventBase


@dataclass(frozen=True, kw_only=True)
class UserRegisteredV1(IntegrationEventBase):
    identity_id: IdentityId
    email: EmailAddress
    phone_number: NonBlankStr
    user_name: NonBlankStr
    first_name: NonBlankStr
    last_name: NonBlankStr
    roles: tuple[str, ...]
    permissions: tuple[str, ...] | None = None


@dataclass(frozen=True, kw_only=True)
class UserStateUpdatedV1(IntegrationEventBase):
    user_id: IdentityId
    old_user_state: UserState
    new_user_state: UserState


WIRE_NAMES: dict[type, str] = {
    UserRegisteredV1: "identity.user-registered.v1",
    UserStateUpdatedV1: "identity.user-state-updated.v1",
}
