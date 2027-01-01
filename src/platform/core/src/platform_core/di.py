"""Dishka provider wiring the core runtime services."""

from dishka import AsyncContainer, Provider, Scope, provide

from platform_abstractions.events import AggregatesDomainEventsRequestStorage, InternalEventBus
from platform_abstractions.messages import MessageMetadataAccessor
from platform_core.domain_events import AggregatesDomainEventsStorage, DomainEventAccessor
from platform_core.event_bus import DefaultInternalEventBus, EventHandlerRegistry
from platform_core.ids import SnowflakeIdGenerator, Uuid7Generator
from platform_core.mediator import MediatorCommandBus, MediatorQueryBus, ScopedMediator
from platform_core.messages import ContextVarMessageMetadataAccessor, MessageEnvelopeFactory
from platform_core.resolver import DependencyResolver, DishkaResolver
from platform_core.type_mapper import TypeMapper, default_type_mapper


class CoreProvider(Provider):
    """Registers the mediator, buses and domain-event services.

    Application-wide services are singletons; everything that touches handlers is
    request-scoped so handlers can depend on request-scoped resources (sessions, users).
    Register a `DomainEventPublisher` (see `DefaultDomainEventPublisher`) in your own provider,
    because it needs the message persistence implementation you choose.

    Args:
        registry: Event handlers known to the internal bus. Created empty when omitted.
        worker_id: Snowflake worker id; give each running instance a distinct value.
    """

    def __init__(self, *, registry: EventHandlerRegistry | None = None, worker_id: int = 0) -> None:
        super().__init__()
        self._registry = registry or EventHandlerRegistry()
        self._snowflake = SnowflakeIdGenerator(worker_id)

    @provide(scope=Scope.APP)
    def type_mapper(self) -> TypeMapper:
        return default_type_mapper

    @provide(scope=Scope.APP)
    def event_handler_registry(self) -> EventHandlerRegistry:
        return self._registry

    @provide(scope=Scope.APP)
    def metadata_accessor(self) -> MessageMetadataAccessor:
        return ContextVarMessageMetadataAccessor()

    @provide(scope=Scope.APP)
    def envelope_factory(self, type_mapper: TypeMapper) -> MessageEnvelopeFactory:
        return MessageEnvelopeFactory(type_mapper)

    @provide(scope=Scope.APP)
    def snowflake_ids(self) -> SnowflakeIdGenerator:
        return self._snowflake

    @provide(scope=Scope.APP)
    def uuid_ids(self) -> Uuid7Generator:
        return Uuid7Generator()

    @provide(scope=Scope.REQUEST)
    def resolver(self, container: AsyncContainer) -> DependencyResolver:
        return DishkaResolver(container)

    @provide(scope=Scope.REQUEST)
    def internal_event_bus(
        self, resolver: DependencyResolver, registry: EventHandlerRegistry
    ) -> InternalEventBus:
        return DefaultInternalEventBus(resolver=resolver, registry=registry)

    @provide(scope=Scope.REQUEST)
    def mediator(self, resolver: DependencyResolver) -> ScopedMediator:
        return ScopedMediator(resolver)

    @provide(scope=Scope.REQUEST)
    def command_bus(self, mediator: ScopedMediator) -> MediatorCommandBus:
        return MediatorCommandBus(mediator)

    @provide(scope=Scope.REQUEST)
    def query_bus(self, mediator: ScopedMediator) -> MediatorQueryBus:
        return MediatorQueryBus(mediator)

    @provide(scope=Scope.REQUEST)
    def aggregates_storage(self) -> AggregatesDomainEventsRequestStorage:
        return AggregatesDomainEventsStorage()

    @provide(scope=Scope.REQUEST)
    def domain_event_accessor(
        self, storage: AggregatesDomainEventsRequestStorage
    ) -> DomainEventAccessor:
        return DomainEventAccessor(storage)
