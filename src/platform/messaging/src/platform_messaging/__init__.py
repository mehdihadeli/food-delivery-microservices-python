"""RabbitMQ messaging over FastStream with transactional outbox, inbox and metadata propagation."""

from platform_messaging.addressing import (
    Destination,
    primary_exchange_name,
    resolve_destination,
    routing_key_of,
)
from platform_messaging.constants import (
    INTERNAL_QUEUE,
    NOTIFICATION_QUEUE,
    PRIMARY_EXCHANGE_POSTFIX,
    PUBLISH_QUEUE,
    WRAPPED_TYPE_HEADER,
)
from platform_messaging.consumer import (
    MessageConsumer,
    MessageScope,
    ScopeFactory,
    dishka_scope_factory,
    register_outbox_subscribers,
    subscribe_to_primary_exchange,
)
from platform_messaging.di import MessagingProvider
from platform_messaging.errors import DuplicateMessageException
from platform_messaging.event_bus import MessagingExternalEventBus, NullExternalEventBus
from platform_messaging.host import MessagingHost
from platform_messaging.options import MessagingOptions, RabbitMqOptions
from platform_messaging.outbox import (
    InProcessMessagePersistenceService,
    MessagingSchema,
    OutboxMessagePersistenceService,
    OutboxRelay,
    create_outbox_broker,
)
from platform_messaging.rabbit import FastStreamDirectPublisher, RabbitPinger, create_rabbit_broker
from platform_messaging.topology import (
    ListenerTopology,
    MessageTopology,
    PublishTopology,
    provision_topology,
)
from platform_messaging.wire import WireCodec, WireMessage

__all__ = [
    "INTERNAL_QUEUE",
    "NOTIFICATION_QUEUE",
    "PRIMARY_EXCHANGE_POSTFIX",
    "PUBLISH_QUEUE",
    "WRAPPED_TYPE_HEADER",
    "Destination",
    "DuplicateMessageException",
    "FastStreamDirectPublisher",
    "InProcessMessagePersistenceService",
    "ListenerTopology",
    "MessageConsumer",
    "MessageScope",
    "MessageTopology",
    "MessagingExternalEventBus",
    "MessagingHost",
    "MessagingOptions",
    "MessagingProvider",
    "MessagingSchema",
    "NullExternalEventBus",
    "OutboxMessagePersistenceService",
    "OutboxRelay",
    "PublishTopology",
    "RabbitMqOptions",
    "RabbitPinger",
    "ScopeFactory",
    "WireCodec",
    "WireMessage",
    "create_outbox_broker",
    "create_rabbit_broker",
    "dishka_scope_factory",
    "primary_exchange_name",
    "provision_topology",
    "register_outbox_subscribers",
    "resolve_destination",
    "routing_key_of",
    "subscribe_to_primary_exchange",
]
