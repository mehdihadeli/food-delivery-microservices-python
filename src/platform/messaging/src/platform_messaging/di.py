"""Dishka provider wiring brokers, publishers, the outbox/inbox, consumers and the host."""

from collections.abc import Sequence

from dishka import AnyOf, AsyncContainer, Provider, Scope, provide
from faststream.rabbit import RabbitBroker
from faststream_outbox import OutboxBroker
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from platform_abstractions.commands import InternalCommand
from platform_abstractions.events import InternalEventBus
from platform_abstractions.messages import (
    BusDirectPublisher,
    ExternalEventBus,
    MessageMetadataAccessor,
    MessagePersistenceService,
)
from platform_abstractions.serialization import Serializer
from platform_core.mediator import MediatorCommandBus
from platform_core.messages import MessageEnvelopeFactory
from platform_core.type_mapper import TypeMapper
from platform_messaging.consumer import (
    MessageConsumer,
    dishka_scope_factory,
    register_outbox_subscribers,
    subscribe_to_primary_exchange,
)
from platform_messaging.event_bus import MessagingExternalEventBus
from platform_messaging.host import MessagingHost
from platform_messaging.options import MessagingOptions, RabbitMqOptions
from platform_messaging.outbox import (
    InProcessMessagePersistenceService,
    MessagingSchema,
    OutboxMessagePersistenceService,
    OutboxRelay,
    create_outbox_broker,
)
from platform_messaging.rabbit import FastStreamDirectPublisher, create_rabbit_broker
from platform_messaging.topology import MessageTopology
from platform_messaging.wire import WireCodec
from platform_serialization.serializers import JsonSerializer


class MessagingProvider(Provider):
    """Registers the messaging services.

    Needs `CoreProvider` (type mapper, envelope factory, metadata accessor, buses). With the
    outbox enabled it also needs `PostgresProvider` (engine, request session, unit of work); the
    outbox tables must exist, see `MessagingSchema.create_all` or add `schema.metadata`
    to your migrations.

    Args:
        rabbit_options: Broker settings; read from `RABBITMQ_*` when omitted.
        messaging_options: Outbox/inbox settings; read from `MESSAGING_*` when omitted.
        consumes: Integration event classes to consume from their primary exchange. They are
            registered with the type mapper and handled by `EventHandler`s of the event bus.
        internal_types: Internal command and notification classes the outbox may carry; they
            are registered with the type mapper so they can be decoded after a restart.
        metadata: Existing `MetaData` to add the outbox tables to, so migrations see them.
        serializer: Payload serializer; JSON by default.
    """

    def __init__(  # noqa: PLR0913 - every argument is an independent, optional setting
        self,
        *,
        rabbit_options: RabbitMqOptions | None = None,
        messaging_options: MessagingOptions | None = None,
        consumes: Sequence[type] = (),
        internal_types: Sequence[type] = (),
        metadata: MetaData | None = None,
        serializer: Serializer | None = None,
    ) -> None:
        super().__init__()
        self._rabbit_options = rabbit_options or RabbitMqOptions()
        self._messaging_options = messaging_options or MessagingOptions()
        self._consumes = tuple(consumes)
        self._internal_types = tuple(internal_types)
        self._metadata = metadata
        self._serializer = serializer or JsonSerializer()
        if self._messaging_options.outbox_enabled:
            self.provide(self._outbox_broker, scope=Scope.APP)
            self.provide(self._outbox_persistence, scope=Scope.REQUEST)
            self.provide(self._host_with_outbox, scope=Scope.APP)
        else:
            self.provide(self._in_process_persistence, scope=Scope.REQUEST)
            self.provide(self._host_without_outbox, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def rabbit_options(self) -> RabbitMqOptions:
        return self._rabbit_options

    @provide(scope=Scope.APP)
    def messaging_options(self) -> MessagingOptions:
        return self._messaging_options

    @provide(scope=Scope.APP)
    def schema(self, options: MessagingOptions) -> MessagingSchema:
        return MessagingSchema(options, self._metadata)

    @provide(scope=Scope.APP)
    def topology(self) -> MessageTopology:
        return MessageTopology()

    @provide(scope=Scope.APP)
    def codec(self, type_mapper: TypeMapper) -> WireCodec:
        type_mapper.register_subclasses(InternalCommand)
        for message_type in (*self._consumes, *self._internal_types):
            type_mapper.register(message_type)
        return WireCodec(self._serializer, type_mapper)

    @provide(scope=Scope.APP)
    def rabbit_broker(self, options: RabbitMqOptions) -> RabbitBroker:
        return create_rabbit_broker(options)

    @provide(scope=Scope.APP)
    def direct_publisher(
        self, broker: RabbitBroker, codec: WireCodec, options: RabbitMqOptions
    ) -> AnyOf[FastStreamDirectPublisher, BusDirectPublisher]:
        return FastStreamDirectPublisher(broker, codec, options)

    @provide(scope=Scope.APP)
    def consumer(
        self,
        codec: WireCodec,
        container: AsyncContainer,
        accessor: MessageMetadataAccessor,
        options: MessagingOptions,
    ) -> MessageConsumer:
        return MessageConsumer(
            codec=codec,
            scope_factory=dishka_scope_factory(container),
            metadata_accessor=accessor,
            options=options,
        )

    @provide(scope=Scope.APP)
    def relay(self, publisher: FastStreamDirectPublisher) -> OutboxRelay:
        return OutboxRelay(publisher)

    @provide(scope=Scope.REQUEST)
    def external_event_bus(
        self,
        factory: MessageEnvelopeFactory,
        publisher: BusDirectPublisher,
        accessor: MessageMetadataAccessor,
        persistence: MessagePersistenceService,
    ) -> ExternalEventBus:
        return MessagingExternalEventBus(
            envelope_factory=factory,
            direct_publisher=publisher,
            metadata_accessor=accessor,
            persistence=persistence,
        )

    def _outbox_broker(self, engine: AsyncEngine, schema: MessagingSchema) -> OutboxBroker:
        return create_outbox_broker(engine, schema)

    def _outbox_persistence(
        self,
        session: AsyncSession,
        broker: OutboxBroker,
        codec: WireCodec,
        factory: MessageEnvelopeFactory,
        schema: MessagingSchema,
    ) -> MessagePersistenceService:
        return OutboxMessagePersistenceService(
            session=session,
            broker=broker,
            codec=codec,
            envelope_factory=factory,
            schema=schema,
        )

    def _in_process_persistence(
        self,
        publisher: BusDirectPublisher,
        command_bus: MediatorCommandBus,
        event_bus: InternalEventBus,
    ) -> MessagePersistenceService:
        return InProcessMessagePersistenceService(
            direct_publisher=publisher, command_bus=command_bus, event_bus=event_bus
        )

    def _host_with_outbox(  # noqa: PLR0913, PLR0917 - injected dependencies
        self,
        rabbit: RabbitBroker,
        outbox: OutboxBroker,
        topology: MessageTopology,
        consumer: MessageConsumer,
        relay: OutboxRelay,
        options: RabbitMqOptions,
    ) -> MessagingHost:
        self._subscribe_consumers(rabbit, consumer, topology)
        register_outbox_subscribers(
            outbox, relay=relay, consumer=consumer, options=self._messaging_options
        )
        return MessagingHost(rabbit=rabbit, outbox=outbox, topology=topology, options=options)

    def _host_without_outbox(
        self,
        rabbit: RabbitBroker,
        topology: MessageTopology,
        consumer: MessageConsumer,
        options: RabbitMqOptions,
    ) -> MessagingHost:
        self._subscribe_consumers(rabbit, consumer, topology)
        return MessagingHost(rabbit=rabbit, outbox=None, topology=topology, options=options)

    def _subscribe_consumers(
        self, rabbit: RabbitBroker, consumer: MessageConsumer, topology: MessageTopology
    ) -> None:
        for message_type in self._consumes:
            subscribe_to_primary_exchange(rabbit, consumer, topology, message_type)
