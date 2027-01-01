from dataclasses import dataclass
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from platform_core.events import DomainNotificationEventWrapper
from platform_core.messages import MessageEnvelopeFactory
from platform_core.type_mapper import TypeMapper
from platform_messaging.constants import (
    INTERNAL_QUEUE,
    NOTIFICATION_QUEUE,
    PUBLISH_QUEUE,
    WRAPPED_TYPE_HEADER,
)
from platform_messaging.errors import DuplicateMessageException
from platform_messaging.outbox import (
    InProcessMessagePersistenceService,
    MessagingSchema,
    OutboxMessagePersistenceService,
    OutboxRelay,
)
from platform_messaging.wire import WireCodec


@dataclass(frozen=True)
class StoredInvoicePaid:
    invoice_id: int


@dataclass(frozen=True)
class StoredRunPayroll:
    month: int


def _service(
    session: AsyncSession,
    broker: AsyncMock,
    codec: WireCodec,
    factory: MessageEnvelopeFactory,
    schema: MessagingSchema,
) -> OutboxMessagePersistenceService:
    return OutboxMessagePersistenceService(
        session=session,
        broker=cast("Any", broker),
        codec=codec,
        envelope_factory=factory,
        schema=schema,
    )


async def should_store_integration_events_in_the_session_when_adding_a_publish_message(
    inbox_session: AsyncSession,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
    schema: MessagingSchema,
) -> None:
    type_mapper.register(StoredInvoicePaid)
    broker = AsyncMock()
    service = _service(inbox_session, broker, codec, envelope_factory, schema)
    envelope = envelope_factory.create(StoredInvoicePaid(invoice_id=9))

    await service.add_publish_message(envelope)

    kwargs = broker.publish.await_args.kwargs
    assert broker.publish.await_args.args == (b'{"invoice_id":9}',)
    assert kwargs["queue"] == PUBLISH_QUEUE
    assert kwargs["session"] is inbox_session
    assert kwargs["headers"]["message-id"] == str(envelope.metadata.message_id)


async def should_use_the_internal_queue_when_adding_an_internal_command(
    inbox_session: AsyncSession,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
    schema: MessagingSchema,
) -> None:
    type_mapper.register(StoredRunPayroll)
    broker = AsyncMock()

    await _service(inbox_session, broker, codec, envelope_factory, schema).add_internal_message(
        StoredRunPayroll(month=2)
    )

    assert broker.publish.await_args.kwargs["queue"] == INTERNAL_QUEUE


async def should_store_the_inner_event_when_adding_a_wrapped_notification(
    inbox_session: AsyncSession,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
    schema: MessagingSchema,
) -> None:
    type_mapper.register(StoredInvoicePaid)
    broker = AsyncMock()

    await _service(inbox_session, broker, codec, envelope_factory, schema).add_notification(
        DomainNotificationEventWrapper(domain_event=StoredInvoicePaid(invoice_id=3))
    )

    kwargs = broker.publish.await_args.kwargs
    assert kwargs["queue"] == NOTIFICATION_QUEUE
    assert WRAPPED_TYPE_HEADER in kwargs["headers"]
    assert broker.publish.await_args.args == (b'{"invoice_id":3}',)


async def should_not_mark_a_plain_notification_when_it_is_not_wrapped(
    inbox_session: AsyncSession,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
    schema: MessagingSchema,
) -> None:
    type_mapper.register(StoredInvoicePaid)
    broker = AsyncMock()

    await _service(inbox_session, broker, codec, envelope_factory, schema).add_notification(
        StoredInvoicePaid(invoice_id=3)
    )

    assert WRAPPED_TYPE_HEADER not in broker.publish.await_args.kwargs["headers"]


async def should_record_the_id_once_when_the_same_message_arrives_twice(
    inbox_session: AsyncSession,
    codec: WireCodec,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
    schema: MessagingSchema,
) -> None:
    service = _service(inbox_session, AsyncMock(), codec, envelope_factory, schema)
    envelope = envelope_factory.create(StoredInvoicePaid(invoice_id=1))

    await service.add_received_message(envelope)
    with pytest.raises(DuplicateMessageException):
        await service.add_received_message(envelope)
    await inbox_session.commit()

    count = await inbox_session.scalar(select(func.count()).select_from(schema.inbox_table))
    assert count == 1


async def should_accept_other_messages_when_one_was_a_duplicate(
    inbox_session: AsyncSession,
    codec: WireCodec,
    envelope_factory: MessageEnvelopeFactory,
    schema: MessagingSchema,
) -> None:
    service = _service(inbox_session, AsyncMock(), codec, envelope_factory, schema)
    first = envelope_factory.create(StoredInvoicePaid(invoice_id=1))

    await service.add_received_message(first)
    with pytest.raises(DuplicateMessageException):
        await service.add_received_message(first)
    await service.add_received_message(envelope_factory.create(StoredInvoicePaid(invoice_id=2)))


async def should_run_everything_immediately_when_the_outbox_is_disabled(
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    direct, commands, events = AsyncMock(), AsyncMock(), AsyncMock()
    service = InProcessMessagePersistenceService(
        direct_publisher=direct,
        command_bus=commands,
        event_bus=events,
    )
    envelope = envelope_factory.create(StoredInvoicePaid(invoice_id=1))

    await service.add_publish_message(envelope)
    await service.add_internal_message(StoredRunPayroll(month=1))
    await service.add_notification(StoredInvoicePaid(invoice_id=1))
    await service.add_received_message(envelope)

    direct.publish.assert_awaited_once_with(envelope)
    commands.send.assert_awaited_once_with(StoredRunPayroll(month=1))
    events.publish.assert_awaited_once_with(StoredInvoicePaid(invoice_id=1))


async def should_publish_the_stored_bytes_when_relaying_without_decoding() -> None:
    publisher = AsyncMock()
    message = AsyncMock()
    message.body = b'{"never": "decoded"}'
    message.headers = {"message-id": "m-1", "message-type": "gone.Type", "correlation-id": "c-1"}

    await OutboxRelay(publisher).relay(message)

    (wire,) = publisher.publish_wire.await_args.args
    assert wire.body == b'{"never": "decoded"}'
    assert wire.message_type == "gone.Type"
    assert wire.correlation_id == "c-1"
