"""Customers integration events (wire names are listed in `WIRE_NAMES`)."""

from datetime import date, datetime

from pydantic.dataclasses import dataclass

from food_delivery_contracts.types import (
    EmailAddress,
    EntityId,
    IdentityId,
    NonBlankStr,
)
from platform_core.events import IntegrationEventBase


@dataclass(frozen=True, kw_only=True)
class CustomerCreatedV1(IntegrationEventBase):
    customer_id: EntityId


@dataclass(frozen=True, kw_only=True)
class CustomerUpdatedV1(IntegrationEventBase):
    id: EntityId
    first_name: NonBlankStr
    last_name: NonBlankStr
    email: EmailAddress
    phone_number: NonBlankStr
    identity_id: IdentityId
    created_at: datetime
    birth_date: date | None = None
    nationality: str | None = None
    address: str | None = None


@dataclass(frozen=True, kw_only=True)
class RestockSubscriptionCreatedV1(IntegrationEventBase):
    customer_id: EntityId
    email: str | None = None


WIRE_NAMES: dict[type, str] = {
    CustomerCreatedV1: "customers.customer-created.v1",
    CustomerUpdatedV1: "customers.customer-updated.v1",
    RestockSubscriptionCreatedV1: "customers.restock-subscription-created.v1",
}
