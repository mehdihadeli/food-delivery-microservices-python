"""Event base types shared by the domain, messaging and event-sourcing packages."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Self
from uuid import UUID

from platform_core.ids import Uuid7Generator
from platform_core.type_mapper import default_type_mapper

_ids = Uuid7Generator()


def new_event_id() -> UUID:
    return _ids.new_id()


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, kw_only=True)
class EventBase:
    """Immutable event with an identity, an occurrence time and a stable type name.

    Subclass with `@dataclass(frozen=True, kw_only=True)` and add your own fields.
    """

    event_id: UUID = field(default_factory=new_event_id)
    occurred_on: datetime = field(default_factory=utc_now)
    event_version: int = -1

    @property
    def event_type(self) -> str:
        """Stable wire name of the event, resolved through the default `TypeMapper`."""
        return default_type_mapper.name_of(type(self))


@dataclass(frozen=True, kw_only=True)
class DomainEventBase(EventBase):
    """An event raised by an aggregate. Stamped with its aggregate when it is queued."""

    aggregate_id: object | None = None
    aggregate_sequence_number: int = 0

    def with_aggregate(self, aggregate_id: object, version: int) -> Self:
        """Returns a copy stamped with the aggregate identity and sequence number."""
        return replace(self, aggregate_id=aggregate_id, aggregate_sequence_number=version)


@dataclass(frozen=True, kw_only=True)
class DomainNotificationEventBase[TEvent](EventBase):
    """A notification derived from a domain event and handled after the commit."""

    domain_event: TEvent


@dataclass(frozen=True, kw_only=True)
class DomainNotificationEventWrapper[TEvent](EventBase):
    """Wraps a domain event so notification handlers can subscribe to it by type.

    The event bus dispatches a wrapper to handlers annotated with
    `DomainNotificationEventWrapper[YourEvent]`.
    """

    domain_event: TEvent


@dataclass(frozen=True, kw_only=True)
class IntegrationEventBase:
    """Base for messages published to other services."""

    message_id: UUID = field(default_factory=new_event_id)
    created: datetime = field(default_factory=utc_now)
