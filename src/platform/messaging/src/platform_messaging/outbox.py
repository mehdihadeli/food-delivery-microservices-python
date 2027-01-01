"""Transactional outbox and inbox on PostgreSQL, built on `faststream-outbox`.

Messages are inserted in the caller's database transaction and delivered after it commits by
polling workers, so a message exists if, and only if, the business change committed. Delivery
is at least once; the inbox de-duplicates what other services send.
"""

from logging import getLogger
from typing import Any, Final, cast

from faststream_outbox import OutboxBroker, make_dlq_table, make_outbox_table
from faststream_outbox.annotations import OutboxMessage
from faststream_outbox.retry import ExponentialRetry
from sqlalchemy import Column, DateTime, MetaData, String, Table, Uuid, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from platform_abstractions.commands import CommandBus
from platform_abstractions.events import InternalEventBus
from platform_abstractions.messages import (
    BusDirectPublisher,
    MessageEnvelope,
    MessageHeaders,
)
from platform_core.events import DomainNotificationEventWrapper, utc_now
from platform_core.messages import MessageEnvelopeFactory
from platform_messaging.constants import (
    INTERNAL_QUEUE,
    NOTIFICATION_QUEUE,
    PUBLISH_QUEUE,
    WRAPPED_TYPE_HEADER,
)
from platform_messaging.errors import DuplicateMessageException
from platform_messaging.options import MessagingOptions
from platform_messaging.rabbit import FastStreamDirectPublisher
from platform_messaging.wire import WireCodec, WireMessage

logger = getLogger(__name__)

WRAPPER_MARKER: Final = "domain-notification-wrapper"


class MessagingSchema:
    """The outbox, dead-letter and inbox tables.

    Add them to your own `MetaData` (so Alembic sees them) by passing it in; otherwise a
    private one is created. Rows that exhaust their retries move to the dead-letter table.
    """

    def __init__(self, options: MessagingOptions, metadata: MetaData | None = None) -> None:
        self.metadata = metadata if metadata is not None else MetaData()
        self.outbox_table: Table = make_outbox_table(self.metadata, options.outbox_table_name)
        self.dlq_table: Table | None = (
            make_dlq_table(self.metadata, options.outbox_dlq_table_name)
            if options.outbox_dlq_table_name
            else None
        )
        self.inbox_table: Table = Table(
            options.inbox_table_name,
            self.metadata,
            Column("message_id", Uuid, primary_key=True),
            Column("name", String(256), nullable=False),
            Column("received_at", DateTime(timezone=True), nullable=False),
        )

    async def create_all(self, engine: AsyncEngine) -> None:
        """Creates missing tables. Use migrations for production schemas."""
        tables = [self.outbox_table, self.inbox_table]
        if self.dlq_table is not None:
            tables.append(self.dlq_table)
        async with engine.begin() as connection:
            await connection.run_sync(self.metadata.create_all, tables=tables)


def create_outbox_broker(engine: AsyncEngine, schema: MessagingSchema) -> OutboxBroker:
    return OutboxBroker(
        engine,
        outbox_table=schema.outbox_table,
        dlq_table=schema.dlq_table,
    )


class OutboxMessagePersistenceService:
    """Stores messages in the caller's session; nothing is sent until that session commits.

    The session must be the one of the current unit of work. Stored messages are picked up by
    `OutboxRelay` and the internal consumers.
    """

    def __init__(
        self,
        *,
        session: AsyncSession,
        broker: OutboxBroker,
        codec: WireCodec,
        envelope_factory: MessageEnvelopeFactory,
        schema: MessagingSchema,
    ) -> None:
        self._session = session
        self._broker = broker
        self._codec = codec
        self._envelope_factory = envelope_factory
        self._schema = schema

    async def add_publish_message(self, envelope: MessageEnvelope[Any]) -> None:
        await self._store(self._codec.encode(envelope), PUBLISH_QUEUE)

    async def add_internal_message(self, command: object) -> None:
        envelope = self._envelope_factory.create(command)
        await self._store(self._codec.encode(envelope), INTERNAL_QUEUE)

    async def add_notification(self, notification: object) -> None:
        """Stores a notification; a domain-notification wrapper is stored as the inner event.

        The wrapper type is generic and cannot be named on the wire, so the inner event is
        stored and the wrapper is rebuilt when the notification is delivered.
        """
        wrapped = isinstance(notification, DomainNotificationEventWrapper)
        payload = notification.domain_event if wrapped else notification
        envelope = self._envelope_factory.create(payload)
        wire = self._codec.encode(envelope)
        if wrapped:
            wire = WireMessage(
                body=wire.body,
                headers={**wire.headers, WRAPPED_TYPE_HEADER: WRAPPER_MARKER},
                message_id=wire.message_id,
                correlation_id=wire.correlation_id,
                message_type=wire.message_type,
                content_type=wire.content_type,
                created=wire.created,
            )
        await self._store(wire, NOTIFICATION_QUEUE)

    async def add_received_message(self, envelope: MessageEnvelope[Any]) -> None:
        """Records a received message id.

        Raises:
            DuplicateMessageException: If the id is already in the inbox, meaning the message
                was handled before and must be skipped.
        """
        metadata = envelope.metadata
        try:
            async with self._session.begin_nested():
                await self._session.execute(
                    insert(self._schema.inbox_table).values(
                        message_id=metadata.message_id,
                        name=metadata.name,
                        received_at=utc_now(),
                    )
                )
        except IntegrityError as exc:
            raise DuplicateMessageException(metadata.message_id) from exc

    async def _store(self, wire: WireMessage, queue: str) -> None:
        await self._broker.publish(
            wire.body,
            queue=queue,
            session=self._session,
            headers=dict(wire.headers),
            correlation_id=wire.correlation_id,
        )
        logger.debug("Stored message %s in the outbox queue %s", wire.message_id, queue)


class InProcessMessagePersistenceService:
    """Used when the outbox is disabled: everything runs immediately and nothing is stored."""

    def __init__(
        self,
        *,
        direct_publisher: BusDirectPublisher,
        command_bus: CommandBus,
        event_bus: InternalEventBus,
    ) -> None:
        self._direct_publisher = direct_publisher
        self._command_bus = command_bus
        self._event_bus = event_bus

    async def add_publish_message(self, envelope: MessageEnvelope[Any]) -> None:
        await self._direct_publisher.publish(envelope)

    async def add_internal_message(self, command: object) -> None:
        await self._command_bus.send(cast("Any", command))

    async def add_notification(self, notification: object) -> None:
        await self._event_bus.publish(notification)

    async def add_received_message(self, envelope: MessageEnvelope[Any]) -> None:
        """No inbox without the outbox: every message is treated as new."""


class OutboxRelay:
    """Delivers stored integration events to RabbitMQ.

    Rows keep their serialized body, so the relay never decodes a message: events published
    before a restart or by an older version are delivered even if their class no longer exists.
    A broker failure fails the row and the retry strategy decides when to try again.
    """

    def __init__(self, publisher: FastStreamDirectPublisher) -> None:
        self._publisher = publisher

    async def relay(self, message: OutboxMessage) -> None:
        headers = {key: str(value) for key, value in message.headers.items()}
        wire = WireMessage(
            body=message.body,
            headers=headers,
            message_id=headers.get(MessageHeaders.MESSAGE_ID),
            correlation_id=headers.get(MessageHeaders.CORRELATION_ID),
            message_type=headers.get(MessageHeaders.MESSAGE_TYPE),
        )
        await self._publisher.publish_wire(wire)


def default_retry_strategy(options: MessagingOptions) -> ExponentialRetry:
    return ExponentialRetry(
        initial_delay_seconds=1.0,
        max_delay_seconds=300.0,
        jitter_factor=0.2,
        max_attempts=options.outbox_max_deliveries,
    )
