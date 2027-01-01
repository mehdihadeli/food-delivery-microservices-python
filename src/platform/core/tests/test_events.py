from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from platform_abstractions.commands import InternalCommand, InternalCommandMapper
from platform_abstractions.events import (
    DomainEvent,
    DomainNotificationEventMapper,
    EventHandler,
    EventMapper,
    HaveExternalEvent,
    HaveNotificationEvent,
    IntegrationEventMapper,
)
from platform_abstractions.messages import MessageEnvelope
from platform_core.domain.aggregate import Aggregate
from platform_core.domain_events import (
    AggregatesDomainEventsStorage,
    DefaultDomainEventPublisher,
    DomainEventAccessor,
    NullDomainEventContext,
    PersistedDomainNotificationEventPublisher,
)
from platform_core.event_bus import DefaultInternalEventBus, EventHandlerRegistry
from platform_core.events import (
    DomainEventBase,
    DomainNotificationEventWrapper,
    IntegrationEventBase,
)
from platform_core.messages import (
    ContextVarMessageMetadataAccessor,
    MessageEnvelopeFactory,
    use_correlation_id,
)
from platform_core.resolver import FactoryResolver


@dataclass(frozen=True, kw_only=True)
class OrderPlaced(DomainEventBase):
    pass


@dataclass(frozen=True, kw_only=True)
class OrderPlacedExternally(DomainEventBase, HaveExternalEvent):
    pass


@dataclass(frozen=True, kw_only=True)
class OrderPlacedNotified(DomainEventBase, HaveNotificationEvent):
    pass


@dataclass(frozen=True, kw_only=True)
class OrderPlacedIntegration(IntegrationEventBase):
    order_id: UUID


class Recorder:
    def __init__(self) -> None:
        self.events: list[object] = []


class RecordingHandler(EventHandler[OrderPlaced]):
    def __init__(self, recorder: Recorder) -> None:
        self._recorder = recorder

    async def handle(self, event: OrderPlaced) -> None:
        self._recorder.events.append(event)


class BaseEventHandler(EventHandler[DomainEventBase]):
    def __init__(self, recorder: Recorder) -> None:
        self._recorder = recorder

    async def handle(self, event: DomainEventBase) -> None:
        self._recorder.events.append(("base", event))


class NotificationHandler(EventHandler[DomainNotificationEventWrapper[OrderPlacedNotified]]):
    def __init__(self, recorder: Recorder) -> None:
        self._recorder = recorder

    async def handle(self, event: DomainNotificationEventWrapper[OrderPlacedNotified]) -> None:
        self._recorder.events.append(event)


class FlakyHandler(EventHandler[OrderPlaced]):
    failures_left = 0
    calls = 0

    async def handle(self, event: OrderPlaced) -> None:
        FlakyHandler.calls += 1
        if FlakyHandler.failures_left > 0:
            FlakyHandler.failures_left -= 1
            message = "transient"
            raise RuntimeError(message)


def make_bus(
    recorder: Recorder, *handlers: type[EventHandler], retries: int = 2
) -> DefaultInternalEventBus:
    registry = EventHandlerRegistry()
    registry.register_all(handlers)
    resolver = FactoryResolver(
        {
            RecordingHandler: lambda: RecordingHandler(recorder),
            BaseEventHandler: lambda: BaseEventHandler(recorder),
            NotificationHandler: lambda: NotificationHandler(recorder),
        }
    )
    return DefaultInternalEventBus(resolver=resolver, registry=registry, retry_count=retries)


async def should_invoke_handler_when_event_type_matches() -> None:
    recorder = Recorder()
    bus = make_bus(recorder, RecordingHandler)

    await bus.publish(OrderPlaced())
    await bus.publish(OrderPlacedExternally())

    assert len(recorder.events) == 1


async def should_invoke_base_type_handler_when_subclass_event_is_published() -> None:
    recorder = Recorder()
    bus = make_bus(recorder, BaseEventHandler)

    await bus.publish_many([OrderPlaced(), OrderPlacedExternally()])

    assert len(recorder.events) == 2


async def should_dispatch_wrapper_to_matching_handler_when_wrapping_notification() -> None:
    recorder = Recorder()
    bus = make_bus(recorder, NotificationHandler)
    inner = OrderPlacedNotified()

    await bus.publish(DomainNotificationEventWrapper(domain_event=inner))
    await bus.publish(DomainNotificationEventWrapper(domain_event=OrderPlaced()))

    assert len(recorder.events) == 1


async def should_retry_handler_when_it_fails_transiently() -> None:
    FlakyHandler.failures_left = 2
    FlakyHandler.calls = 0
    bus = make_bus(Recorder(), FlakyHandler, retries=2)

    await bus.publish(OrderPlaced())

    assert FlakyHandler.calls == 3


async def should_raise_when_handler_keeps_failing() -> None:
    FlakyHandler.failures_left = 10
    FlakyHandler.calls = 0
    bus = make_bus(Recorder(), FlakyHandler, retries=1)

    with pytest.raises(RuntimeError, match="transient"):
        await bus.publish(OrderPlaced())

    assert FlakyHandler.calls == 2


def should_reject_registration_when_handler_has_no_annotation() -> None:
    class Bad:
        async def handle(self, event) -> None:
            return None

    with pytest.raises(TypeError, match="annotate"):
        EventHandlerRegistry().register(Bad)  # ty: ignore[invalid-argument-type]


def should_deduplicate_registrations_when_same_handler_is_registered_twice() -> None:
    registry = EventHandlerRegistry()

    registry.register(RecordingHandler)
    registry.register(RecordingHandler)

    assert registry.handlers_for(OrderPlaced()) == [RecordingHandler]


class OrderAggregate(Aggregate[int]):
    def __init__(self) -> None:
        self.id = 1


def should_collect_events_once_when_aggregate_is_added_twice() -> None:
    storage = AggregatesDomainEventsStorage()
    aggregate = OrderAggregate()
    aggregate.add_domain_event(OrderPlaced())

    first = storage.add_events_from_aggregate(aggregate)
    second = storage.add_events_from_aggregate(aggregate)

    assert len(first) == 1
    assert second == ()
    assert len(storage.get_all_uncommitted_events()) == 1


def should_ignore_non_aggregates_when_collecting_events() -> None:
    assert AggregatesDomainEventsStorage().add_events_from_aggregate(object()) == ()


def should_deduplicate_by_event_id_when_adding_events() -> None:
    storage = AggregatesDomainEventsStorage()
    event = OrderPlaced()

    storage.add_events([event, event])

    assert len(storage.get_all_uncommitted_events()) == 1


def should_empty_storage_when_events_are_dequeued() -> None:
    storage = AggregatesDomainEventsStorage()
    storage.add_events([OrderPlaced()])

    assert len(storage.dequeue_uncommitted_domain_events()) == 1
    assert storage.get_all_uncommitted_events() == ()


class StaticContext:
    def __init__(self, events: Sequence[DomainEvent]) -> None:
        self._events = events

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        return self._events


def should_fall_back_to_context_when_storage_is_empty() -> None:
    event = OrderPlaced()
    accessor = DomainEventAccessor(AggregatesDomainEventsStorage(), StaticContext([event]))

    assert accessor.dequeue_uncommitted_domain_events() == [event]


def should_prefer_storage_when_both_sources_have_events() -> None:
    storage = AggregatesDomainEventsStorage()
    stored = OrderPlaced()
    storage.add_events([stored])
    accessor = DomainEventAccessor(storage, StaticContext([OrderPlaced()]))

    assert accessor.dequeue_uncommitted_domain_events() == (stored,)


def should_return_nothing_when_context_is_null() -> None:
    accessor = DomainEventAccessor(AggregatesDomainEventsStorage(), NullDomainEventContext())

    assert accessor.dequeue_uncommitted_domain_events() == ()


class RecordingPersistence:
    def __init__(self) -> None:
        self.published: list[MessageEnvelope[object]] = []
        self.internal: list[object] = []
        self.notifications: list[object] = []

    async def add_publish_message(self, envelope: MessageEnvelope[object]) -> None:
        self.published.append(envelope)

    async def add_received_message(self, envelope: MessageEnvelope[object]) -> None:
        raise NotImplementedError

    async def add_internal_message(self, command: object) -> None:
        self.internal.append(command)

    async def add_notification(self, notification: object) -> None:
        self.notifications.append(notification)


class MapEverything(EventMapper):
    def map_to_integration_event(self, domain_event: DomainEvent) -> object | None:
        return OrderPlacedIntegration(order_id=uuid4())

    def map_to_domain_notification_event(self, domain_event: DomainEvent) -> object | None:
        return "mapped-notification"


class MapOnlyIntegration(IntegrationEventMapper):
    def map_to_integration_event(self, domain_event: DomainEvent) -> object | None:
        return OrderPlacedIntegration(order_id=UUID(int=1))


class MapOnlyNotification(DomainNotificationEventMapper):
    def map_to_domain_notification_event(self, domain_event: DomainEvent) -> object | None:
        return "single-purpose-notification"


@dataclass(frozen=True, kw_only=True)
class FollowUp(InternalCommand):
    pass


class MapFollowUp(InternalCommandMapper):
    def map_to_internal_command(self, domain_event: object) -> InternalCommand | None:
        return FollowUp()


def make_publisher(
    persistence: RecordingPersistence,
    recorder: Recorder,
    *,
    event_mappers: Sequence[EventMapper] = (),
    integration_mappers: Sequence[IntegrationEventMapper] = (),
    notification_mappers: Sequence[DomainNotificationEventMapper] = (),
    command_mappers: Sequence[InternalCommandMapper] = (),
) -> DefaultDomainEventPublisher:
    return DefaultDomainEventPublisher(
        internal_event_bus=make_bus(recorder, RecordingHandler),
        persistence=persistence,
        notification_publisher=PersistedDomainNotificationEventPublisher(persistence),
        envelope_factory=MessageEnvelopeFactory(),
        metadata_accessor=ContextVarMessageMetadataAccessor(),
        event_mappers=event_mappers,
        integration_event_mappers=integration_mappers,
        notification_mappers=notification_mappers,
        internal_command_mappers=command_mappers,
    )


async def should_only_notify_in_process_when_event_has_no_markers_or_mappers() -> None:
    persistence, recorder = RecordingPersistence(), Recorder()

    await make_publisher(persistence, recorder).publish(OrderPlaced())

    assert len(recorder.events) == 1
    assert persistence.published == []
    assert persistence.notifications == []


async def should_store_notification_when_event_is_marked() -> None:
    persistence = RecordingPersistence()
    event = OrderPlacedNotified()

    await make_publisher(persistence, Recorder()).publish(event)

    [notification] = persistence.notifications
    assert isinstance(notification, DomainNotificationEventWrapper)
    assert notification.domain_event == event


async def should_outbox_event_with_correlation_when_event_is_marked_external() -> None:
    persistence = RecordingPersistence()
    correlation_id = uuid4()
    event = OrderPlacedExternally()

    with use_correlation_id(correlation_id):
        await make_publisher(persistence, Recorder()).publish(event)

    [envelope] = persistence.published
    assert envelope.message == event
    assert envelope.metadata.correlation_id == correlation_id
    assert envelope.metadata.causation_id == event.event_id


async def should_prefer_event_mappers_when_several_mappers_apply() -> None:
    persistence = RecordingPersistence()

    await make_publisher(
        persistence,
        Recorder(),
        event_mappers=[MapEverything()],
        integration_mappers=[MapOnlyIntegration()],
        notification_mappers=[MapOnlyNotification()],
    ).publish(OrderPlaced())

    [envelope] = persistence.published
    assert isinstance(envelope.message, OrderPlacedIntegration)
    assert envelope.message.order_id != UUID(int=1)
    assert persistence.notifications == ["mapped-notification"]


async def should_use_single_purpose_mappers_when_no_event_mapper_matches() -> None:
    persistence = RecordingPersistence()

    await make_publisher(
        persistence,
        Recorder(),
        integration_mappers=[MapOnlyIntegration()],
        notification_mappers=[MapOnlyNotification()],
    ).publish(OrderPlaced())

    [envelope] = persistence.published
    assert isinstance(envelope.message, OrderPlacedIntegration)
    assert envelope.message.order_id == UUID(int=1)
    assert persistence.notifications == ["single-purpose-notification"]


async def should_schedule_internal_commands_when_command_mapper_returns_one() -> None:
    persistence = RecordingPersistence()

    await make_publisher(persistence, Recorder(), command_mappers=[MapFollowUp()]).publish(
        OrderPlaced()
    )

    assert len(persistence.internal) == 1
    assert isinstance(persistence.internal[0], FollowUp)


async def should_publish_every_event_when_publishing_many() -> None:
    recorder = Recorder()

    await make_publisher(RecordingPersistence(), recorder).publish_many(
        [OrderPlaced(), OrderPlaced()]
    )

    assert len(recorder.events) == 2
