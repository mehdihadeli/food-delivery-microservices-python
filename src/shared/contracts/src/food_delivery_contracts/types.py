"""Validated field types shared by the integration events.

Events are pydantic dataclasses, so these constraints run when an event is constructed and when
it is deserialized from the wire.
"""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, EmailStr, Field

__all__ = ["EmailAddress", "EntityId", "IdentityId", "NonBlankStr", "Quantity", "Stock"]


def _reject_empty_uuid(value: UUID) -> UUID:
    if value.int == 0:
        message = "must not be the empty UUID"
        raise ValueError(message)
    return value


EntityId = Annotated[int, Field(gt=0, description="Snowflake identifier, always positive.")]
Quantity = Annotated[int, Field(gt=0, description="A number of units, at least one.")]
Stock = Annotated[int, Field(ge=0, description="Units on hand. Zero is valid.")]
NonBlankStr = Annotated[str, Field(min_length=1, pattern=r"\S")]
EmailAddress = EmailStr
IdentityId = Annotated[UUID, AfterValidator(_reject_empty_uuid)]
