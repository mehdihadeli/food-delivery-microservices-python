"""Event contracts: domain events, notifications, handlers, mappers and publishers."""

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Protocol, Self, runtime_checkable
from uuid import UUID


@runtime_checkable
class Event(Protocol):
    """An immutable fact. Attributes are read-only so frozen dataclasses satisfy the contract."""

    @property
    def event_id(self) -> UUID: ...

    @property
    def occurred_on(self) -> datetime: ...

    @property
    def event_type(self) -> str: ...


@runtime_checkable
class DomainEvent(Event, Protocol):
    @property
    def aggregate_id(self) -> object | None: ...

    @property
    def aggregate_sequence_number(self) -> int: ...

    def with_aggregate(self, aggregate_id: object, version: int) -> Self: ...


@runtime_checkable
class DomainNotificationEvent[TEvent: DomainEvent](Event, Protocol):
    """An in-process notification derived from a domain event, handled after commit."""

    @property
    def domain_event(self) -> TEvent: ...


class HaveNotificationEvent(ABC):  # noqa: B024 - marker for domain events
    """Marker: the domain event is also published as a domain notification."""


class HaveExternalEvent(ABC):  # noqa: B024 - marker for domain events
    """Marker: the domain event is also published as an integration event."""


class EventHandler[TEvent](ABC):
    """Handles one event type. Integration events are handled without satisfying `Event`."""

    @abstractmethod
    async def handle(self, event: TEvent) -> None: ...


class DomainEventHandler[TEvent: DomainEvent](EventHandler[TEvent], ABC):
    """Handles a domain event inside the originating transaction."""


class DomainNotificationEventHandler[TNotification: Event](EventHandler[TNotification], ABC):
    """Handles a domain notification after the originating transaction commits."""


class EventMapper(ABC):
    """Maps a domain event to the integration event and/or notification it should raise."""

    @abstractmethod
    def map_to_integration_event(self, domain_event: DomainEvent) -> object | None: ...

    @abstractmethod
    def map_to_domain_notification_event(self, domain_event: DomainEvent) -> object | None: ...


class IntegrationEventMapper(ABC):
    @abstractmethod
    def map_to_integration_event(self, domain_event: DomainEvent) -> object | None: ...


class DomainNotificationEventMapper(ABC):
    @abstractmethod
    def map_to_domain_notification_event(self, domain_event: DomainEvent) -> object | None: ...


class InternalEventBus(Protocol):
    """In-process publish/subscribe for events and message envelopes."""

    async def publish(self, event: object) -> None: ...

    async def publish_many(self, events: Iterable[object]) -> None: ...


class DomainEventPublisher(Protocol):
    """Fans a domain event out to handlers, the outbox and notification channels."""

    async def publish(self, domain_event: DomainEvent) -> None: ...

    async def publish_many(self, domain_events: Iterable[DomainEvent]) -> None: ...


class DomainNotificationEventPublisher(Protocol):
    async def publish(self, notification: object) -> None: ...


class DomainEventContext(Protocol):
    """Source of events raised outside tracked aggregates (for example by a unit of work)."""

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]: ...


class DomainEventsAccessor(Protocol):
    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]: ...


class AggregatesDomainEventsRequestStorage(Protocol):
    """Request-scoped buffer holding events dequeued from aggregates until commit."""

    def add_events_from_aggregate(self, aggregate: object) -> Sequence[DomainEvent]: ...

    def add_events(self, events: Sequence[DomainEvent]) -> None: ...

    def get_all_uncommitted_events(self) -> Sequence[DomainEvent]: ...

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]: ...

    def clear_domain_events(self) -> None: ...
