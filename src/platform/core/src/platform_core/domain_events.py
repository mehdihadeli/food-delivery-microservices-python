"""Domain-event plumbing: request storage, accessor and the publisher."""

from collections.abc import Iterable, Sequence
from logging import getLogger

from platform_abstractions.commands import InternalCommandMapper
from platform_abstractions.events import (
    AggregatesDomainEventsRequestStorage,
    DomainEvent,
    DomainEventContext,
    DomainNotificationEventMapper,
    DomainNotificationEventPublisher,
    EventMapper,
    HaveExternalEvent,
    HaveNotificationEvent,
    IntegrationEventMapper,
    InternalEventBus,
)
from platform_abstractions.messages import MessageMetadataAccessor, MessagePersistenceService
from platform_core.events import DomainNotificationEventWrapper
from platform_core.messages import MessageEnvelopeFactory

logger = getLogger(__name__)


class AggregatesDomainEventsStorage:
    """Request-scoped buffer for events dequeued from aggregates until the unit of work commits."""

    def __init__(self) -> None:
        self._events: list[DomainEvent] = []

    def add_events_from_aggregate(self, aggregate: object) -> Sequence[DomainEvent]:
        """Moves the aggregate's queued events into the buffer and returns them."""
        dequeue = getattr(aggregate, "dequeue_uncommitted_domain_events", None)
        if dequeue is None:
            return ()
        events: Sequence[DomainEvent] = dequeue()
        self.add_events(events)
        return events

    def add_events(self, events: Sequence[DomainEvent]) -> None:
        known = {event.event_id for event in self._events}
        for event in events:
            if event.event_id not in known:
                self._events.append(event)
                known.add(event.event_id)

    def get_all_uncommitted_events(self) -> Sequence[DomainEvent]:
        return tuple(self._events)

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        events = tuple(self._events)
        self._events.clear()
        return events

    def clear_domain_events(self) -> None:
        self._events.clear()


class NullDomainEventContext:
    """Context with no events, for units of work that never raise events outside aggregates."""

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        return ()


class DomainEventAccessor:
    """Collects pending domain events from the request storage, then from the event context."""

    def __init__(
        self,
        storage: AggregatesDomainEventsRequestStorage,
        context: DomainEventContext | None = None,
    ) -> None:
        self._storage = storage
        self._context = context or NullDomainEventContext()

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        events = self._storage.dequeue_uncommitted_domain_events()
        if events:
            return events
        return self._context.dequeue_uncommitted_domain_events()


class PersistedDomainNotificationEventPublisher:
    """Stores notifications so they are delivered after the commit, together with the outbox."""

    def __init__(self, persistence: MessagePersistenceService) -> None:
        self._persistence = persistence

    async def publish(self, notification: object) -> None:
        await self._persistence.add_notification(notification)


class DefaultDomainEventPublisher:
    """Fans a domain event out to in-process handlers, notifications, outbox and commands.

    1. The event goes to the internal bus (handlers run in the originating transaction).
    2. A notification is produced by a mapper, or by wrapping events marked
       `HaveNotificationEvent`, and handed to the notification publisher.
    3. An integration event is produced by a mapper, or the event itself when marked
       `HaveExternalEvent`, and stored in the outbox with the current correlation id.
    4. Internal-command mappers may schedule follow-up commands.

    `EventMapper` implementations take precedence over the single-purpose mappers.
    """

    def __init__(  # noqa: PLR0913 - collaborators are injected explicitly
        self,
        *,
        internal_event_bus: InternalEventBus,
        persistence: MessagePersistenceService,
        notification_publisher: DomainNotificationEventPublisher,
        envelope_factory: MessageEnvelopeFactory,
        metadata_accessor: MessageMetadataAccessor,
        event_mappers: Sequence[EventMapper] = (),
        integration_event_mappers: Sequence[IntegrationEventMapper] = (),
        notification_mappers: Sequence[DomainNotificationEventMapper] = (),
        internal_command_mappers: Sequence[InternalCommandMapper] = (),
    ) -> None:
        self._bus = internal_event_bus
        self._persistence = persistence
        self._notification_publisher = notification_publisher
        self._envelope_factory = envelope_factory
        self._metadata_accessor = metadata_accessor
        self._event_mappers = event_mappers
        self._integration_event_mappers = integration_event_mappers
        self._notification_mappers = notification_mappers
        self._internal_command_mappers = internal_command_mappers

    async def publish(self, domain_event: DomainEvent) -> None:
        await self._bus.publish(domain_event)

        notification = self._notification_for(domain_event)
        if notification is not None:
            await self._notification_publisher.publish(notification)

        integration_event = self._integration_event_for(domain_event)
        if integration_event is not None:
            envelope = self._envelope_factory.create(
                integration_event,
                correlation_id=self._metadata_accessor.get_correlation_id(),
                causation_id=domain_event.event_id,
            )
            await self._persistence.add_publish_message(envelope)

        for command_mapper in self._internal_command_mappers:
            command = command_mapper.map_to_internal_command(domain_event)
            if command is not None:
                await self._persistence.add_internal_message(command)

    async def publish_many(self, domain_events: Iterable[DomainEvent]) -> None:
        for domain_event in domain_events:
            await self.publish(domain_event)

    def _notification_for(self, domain_event: DomainEvent) -> object | None:
        for event_mapper in self._event_mappers:
            mapped = event_mapper.map_to_domain_notification_event(domain_event)
            if mapped is not None:
                return mapped
        for notification_mapper in self._notification_mappers:
            mapped = notification_mapper.map_to_domain_notification_event(domain_event)
            if mapped is not None:
                return mapped
        if isinstance(domain_event, HaveNotificationEvent):
            return DomainNotificationEventWrapper(domain_event=domain_event)
        return None

    def _integration_event_for(self, domain_event: DomainEvent) -> object | None:
        for event_mapper in self._event_mappers:
            mapped = event_mapper.map_to_integration_event(domain_event)
            if mapped is not None:
                return mapped
        for integration_mapper in self._integration_event_mappers:
            mapped = integration_mapper.map_to_integration_event(domain_event)
            if mapped is not None:
                return mapped
        if isinstance(domain_event, HaveExternalEvent):
            return domain_event
        return None
