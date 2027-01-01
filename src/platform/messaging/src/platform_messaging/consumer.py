"""Receiving messages: RabbitMQ consumers, the inbox and the internal outbox queues."""

from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from logging import getLogger
from typing import Any, cast

from dishka import AsyncContainer
from faststream import AckPolicy
from faststream.rabbit import RabbitBroker
from faststream.rabbit.annotations import RabbitMessage
from faststream_outbox import OutboxBroker
from faststream_outbox.annotations import OutboxMessage
from faststream_outbox.subscriber.usecase import OutboxSubscriber

from platform_abstractions.commands import CommandBus
from platform_abstractions.events import InternalEventBus
from platform_abstractions.messages import (
    MessageEnvelope,
    MessageMetadataAccessor,
    MessagePersistenceService,
)
from platform_abstractions.persistence import UnitOfWork
from platform_core.events import DomainNotificationEventWrapper
from platform_core.mediator import MediatorCommandBus
from platform_messaging.constants import (
    INTERNAL_QUEUE,
    NOTIFICATION_QUEUE,
    PUBLISH_QUEUE,
    WRAPPED_TYPE_HEADER,
)
from platform_messaging.errors import DuplicateMessageException
from platform_messaging.options import MessagingOptions
from platform_messaging.outbox import OutboxRelay, default_retry_strategy
from platform_messaging.topology import (
    MessageTopology,
    durable_direct_exchange,
    listener_queue,
)
from platform_messaging.wire import WireCodec, WireMessage
from platform_serialization.errors import SerializationException

logger = getLogger(__name__)


@dataclass(frozen=True, slots=True)
class MessageScope:
    """The services used to process one received message inside one unit of work."""

    persistence: MessagePersistenceService
    event_bus: InternalEventBus
    command_bus: CommandBus
    commit: Callable[[], Awaitable[None]]


ScopeFactory = Callable[[], AbstractAsyncContextManager[MessageScope]]


def dishka_scope_factory(container: AsyncContainer) -> ScopeFactory:
    """Opens one request scope per message, so each message gets its own session and handlers."""

    @asynccontextmanager
    async def open_scope() -> AsyncGenerator[MessageScope]:
        async with container() as request:
            unit_of_work = await request.get(UnitOfWork)
            yield MessageScope(
                persistence=await request.get(MessagePersistenceService),
                event_bus=await request.get(InternalEventBus),
                command_bus=await request.get(MediatorCommandBus),
                commit=unit_of_work.commit,
            )

    return open_scope


def wire_from_rabbit(message: RabbitMessage) -> WireMessage:
    """Reads the transport frame of a RabbitMQ delivery."""
    headers = {str(key): str(value) for key, value in (message.headers or {}).items()}
    return WireMessage(
        body=message.body,
        headers=headers,
        message_id=message.message_id,
        correlation_id=message.correlation_id,
        content_type=message.content_type,
    )


def wire_from_outbox(message: OutboxMessage) -> WireMessage:
    headers = {str(key): str(value) for key, value in message.headers.items()}
    return WireMessage(body=message.body, headers=headers)


class MessageConsumer:
    """Runs received messages through the application inside a transaction.

    Every message is processed in its own scope: the message is recorded in the inbox, handed to
    the in-process handlers (with its correlation and causation ids in context) and committed
    together with everything the handlers changed. A failure rolls it all back, including the
    inbox record, so the redelivery is processed again.
    """

    def __init__(
        self,
        *,
        codec: WireCodec,
        scope_factory: ScopeFactory,
        metadata_accessor: MessageMetadataAccessor,
        options: MessagingOptions,
    ) -> None:
        self._codec = codec
        self._scope_factory = scope_factory
        self._metadata_accessor = metadata_accessor
        self._options = options

    async def handle_external(self, wire: WireMessage, message_type: type) -> None:
        """Handles an integration event received from another service."""
        try:
            envelope = self._codec.decode_as(wire, message_type)
        except SerializationException:
            logger.exception("Dropping undecodable %s message", message_type.__name__)
            return
        async with self._scope_factory() as scope:
            if self._options.inbox_enabled:
                try:
                    await scope.persistence.add_received_message(envelope)
                except DuplicateMessageException:
                    logger.info(
                        "Skipping already received message %s", envelope.metadata.message_id
                    )
                    return
            await self._dispatch(envelope, scope.event_bus.publish)
            await scope.commit()

    async def handle_internal(self, wire: WireMessage) -> None:
        """Runs an internal command stored in the outbox."""
        envelope = self._codec.decode(wire)
        async with self._scope_factory() as scope:
            await self._dispatch(
                envelope, lambda command: scope.command_bus.send(cast("Any", command))
            )
            await scope.commit()

    async def handle_notification(self, wire: WireMessage) -> None:
        """Publishes a stored notification to the in-process event handlers."""
        envelope = self._codec.decode(wire)
        message = envelope.message
        if WRAPPED_TYPE_HEADER in wire.headers:
            message = DomainNotificationEventWrapper(domain_event=message)
        async with self._scope_factory() as scope:
            await self._dispatch(envelope, lambda _: scope.event_bus.publish(message))
            await scope.commit()

    async def _dispatch(
        self,
        envelope: MessageEnvelope[Any],
        publish: Callable[[object], Awaitable[object]],
    ) -> None:
        with self._metadata_accessor.use(envelope.metadata):
            await publish(envelope.message)


def subscribe_to_primary_exchange(
    broker: RabbitBroker,
    consumer: MessageConsumer,
    topology: MessageTopology,
    message_type: type,
    queue_name: str | None = None,
) -> None:
    """Consumes `message_type` from the queue bound to its primary exchange.

    The queue is registered in `topology` (declared at startup with a dead-letter queue). The
    in-process handlers are retried by the event bus first; a failure that still escapes is
    rejected without requeue, so the broker moves the message to the dead-letter queue instead
    of redelivering it forever. Poison messages that cannot be decoded are logged and dropped.
    """
    listener = topology.listen_to_primary_exchange(message_type, queue_name)
    queue = listener_queue(listener)
    exchange = durable_direct_exchange(listener.exchange_name)

    @broker.subscriber(queue, exchange, ack_policy=AckPolicy.REJECT_ON_ERROR)
    async def receive(message: RabbitMessage) -> None:
        await consumer.handle_external(wire_from_rabbit(message), message_type)


def register_outbox_subscribers(
    broker: OutboxBroker,
    *,
    relay: OutboxRelay,
    consumer: MessageConsumer,
    options: MessagingOptions,
) -> None:
    """Registers the workers that drain the outbox queues."""
    retry = default_retry_strategy(options)

    def subscriber(queue: str) -> OutboxSubscriber:
        return broker.subscriber(
            queue,
            max_workers=options.outbox_max_workers,
            fetch_batch_size=options.outbox_fetch_batch_size,
            min_fetch_interval=options.outbox_min_fetch_interval_seconds,
            max_fetch_interval=options.outbox_max_fetch_interval_seconds,
            retry_strategy=retry,
        )

    subscriber(PUBLISH_QUEUE)(relay.relay)

    @subscriber(INTERNAL_QUEUE)
    async def run_internal(message: OutboxMessage) -> None:
        await consumer.handle_internal(wire_from_outbox(message))

    @subscriber(NOTIFICATION_QUEUE)
    async def run_notification(message: OutboxMessage) -> None:
        await consumer.handle_notification(wire_from_outbox(message))
