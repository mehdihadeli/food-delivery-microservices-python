"""Catalogs-specific composition of platform services."""

from dishka import Provider, Scope, provide

from catalogs.products.integration_event_mapper import ProductIntegrationEventMapper
from platform_abstractions.commands import CommandBus
from platform_abstractions.events import DomainEventPublisher, InternalEventBus
from platform_abstractions.messages import MessageMetadataAccessor, MessagePersistenceService
from platform_abstractions.queries import QueryBus
from platform_core.behaviors import DiagnosticsBehavior, LoggingBehavior
from platform_core.domain_events import (
    DefaultDomainEventPublisher,
    PersistedDomainNotificationEventPublisher,
)
from platform_core.mediator import MediatorCommandBus, MediatorQueryBus
from platform_core.messages import MessageEnvelopeFactory


class CatalogsProvider(Provider):
    """Binds the mediator buses and transactional domain event publisher."""

    @provide(scope=Scope.REQUEST)
    def logging_behavior(self) -> LoggingBehavior:
        return LoggingBehavior()

    @provide(scope=Scope.REQUEST)
    def diagnostics_behavior(self) -> DiagnosticsBehavior:
        return DiagnosticsBehavior()

    @provide(scope=Scope.REQUEST)
    def command_bus(self, bus: MediatorCommandBus) -> CommandBus:
        return bus

    @provide(scope=Scope.REQUEST)
    def query_bus(self, bus: MediatorQueryBus) -> QueryBus:
        return bus

    @provide(scope=Scope.REQUEST)
    def domain_event_publisher(
        self,
        internal_event_bus: InternalEventBus,
        persistence: MessagePersistenceService,
        envelope_factory: MessageEnvelopeFactory,
        metadata_accessor: MessageMetadataAccessor,
    ) -> DomainEventPublisher:
        return DefaultDomainEventPublisher(
            internal_event_bus=internal_event_bus,
            persistence=persistence,
            notification_publisher=PersistedDomainNotificationEventPublisher(persistence),
            envelope_factory=envelope_factory,
            metadata_accessor=metadata_accessor,
            integration_event_mappers=(ProductIntegrationEventMapper(),),
        )
