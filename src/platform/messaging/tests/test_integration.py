"""Runs against real RabbitMQ and PostgreSQL started with Docker; skipped without Docker."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, cast
from unittest.mock import AsyncMock
from uuid import uuid4

import aio_pika
import pytest
from aio_pika.abc import AbstractIncomingMessage
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from platform_core.messages import ContextVarMessageMetadataAccessor, MessageEnvelopeFactory
from platform_core.type_mapper import TypeMapper
from platform_messaging.consumer import (
    MessageConsumer,
    MessageScope,
    register_outbox_subscribers,
    subscribe_to_primary_exchange,
)
from platform_messaging.errors import DuplicateMessageException
from platform_messaging.host import MessagingHost
from platform_messaging.options import MessagingOptions, RabbitMqOptions
from platform_messaging.outbox import (
    MessagingSchema,
    OutboxMessagePersistenceService,
    OutboxRelay,
    create_outbox_broker,
)
from platform_messaging.rabbit import FastStreamDirectPublisher, RabbitPinger, create_rabbit_broker
from platform_messaging.topology import MessageTopology
from platform_messaging.wire import WireCodec
from platform_serialization.serializers import JsonSerializer

pytestmark = pytest.mark.integration

WAIT_SECONDS = 20.0


@dataclass(frozen=True)
class LiveInvoicePaid:
    invoice_id: int


@dataclass(frozen=True)
class LiveRunPayroll:
    month: int


class Recorder:
    """Collects what the consumer hands to the application."""

    def __init__(self) -> None:
        self.events: asyncio.Queue[object] = asyncio.Queue()
        self.commands: asyncio.Queue[object] = asyncio.Queue()
        self.seen_ids: set[object] = set()

    async def publish(self, event: object) -> None:
        await self.events.put(event)

    async def send(self, command: object) -> None:
        await self.commands.put(command)

    async def add_received_message(self, envelope: Any) -> None:
        if envelope.metadata.message_id in self.seen_ids:
            raise DuplicateMessageException(envelope.metadata.message_id)
        self.seen_ids.add(envelope.metadata.message_id)

    @asynccontextmanager
    async def scope(self) -> AsyncGenerator[MessageScope]:
        yield MessageScope(
            persistence=cast("Any", self),
            event_bus=cast("Any", self),
            command_bus=cast("Any", self),
            commit=AsyncMock(),
        )


class FailingRecorder(Recorder):
    """Fails every delivery so the consumer rejects it."""

    async def publish(self, event: object) -> None:
        raise RuntimeError("forced handler failure")


def _rabbit_options(url: str) -> RabbitMqOptions:
    return RabbitMqOptions(connection_string=SecretStr(url))


async def _next_dead_letter(url: str, queue_name: str) -> AbstractIncomingMessage:
    connection = await aio_pika.connect_robust(url)
    try:
        channel = await connection.channel()
        queue = await channel.declare_queue(queue_name, passive=True)
        while True:
            message = await queue.get(no_ack=True, fail=False)
            if message is not None:
                return message
            await asyncio.sleep(0.1)
    finally:
        await connection.close()


def _codec(type_mapper: TypeMapper) -> WireCodec:
    return WireCodec(JsonSerializer(), type_mapper)


async def should_deliver_an_integration_event_when_publishing_directly_through_rabbitmq(
    rabbit_url: str, type_mapper: TypeMapper, envelope_factory: MessageEnvelopeFactory
) -> None:
    options = _rabbit_options(rabbit_url)
    codec = _codec(type_mapper)
    type_mapper.register(LiveInvoicePaid)
    recorder = Recorder()
    consumer = MessageConsumer(
        codec=codec,
        scope_factory=recorder.scope,
        metadata_accessor=ContextVarMessageMetadataAccessor(),
        options=MessagingOptions(),
    )
    broker = create_rabbit_broker(options)
    topology = MessageTopology()
    topology.publish_to_primary_exchange(LiveInvoicePaid)
    subscribe_to_primary_exchange(broker, consumer, topology, LiveInvoicePaid, "live_invoices")
    publisher = FastStreamDirectPublisher(broker, codec, options)

    async with MessagingHost(rabbit=broker, outbox=None, topology=topology, options=options):
        assert await RabbitPinger(broker).ping() is True
        envelope = envelope_factory.create(LiveInvoicePaid(invoice_id=42), correlation_id=uuid4())
        await publisher.publish(envelope)

        received = await asyncio.wait_for(recorder.events.get(), WAIT_SECONDS)

    assert received == LiveInvoicePaid(invoice_id=42)


async def should_skip_the_second_delivery_when_the_same_message_is_received_twice(
    rabbit_url: str, type_mapper: TypeMapper, envelope_factory: MessageEnvelopeFactory
) -> None:
    options = _rabbit_options(rabbit_url)
    codec = _codec(type_mapper)
    type_mapper.register(LiveInvoicePaid)
    recorder = Recorder()
    consumer = MessageConsumer(
        codec=codec,
        scope_factory=recorder.scope,
        metadata_accessor=ContextVarMessageMetadataAccessor(),
        options=MessagingOptions(),
    )
    broker = create_rabbit_broker(options)
    topology = MessageTopology()
    subscribe_to_primary_exchange(broker, consumer, topology, LiveInvoicePaid, "live_dedupe")
    publisher = FastStreamDirectPublisher(broker, codec, options)
    envelope = envelope_factory.create(LiveInvoicePaid(invoice_id=7))

    async with MessagingHost(rabbit=broker, outbox=None, topology=topology, options=options):
        await publisher.publish(envelope)
        await publisher.publish(envelope)
        await asyncio.wait_for(recorder.events.get(), WAIT_SECONDS)
        await asyncio.sleep(1.0)

    assert recorder.events.empty()


async def should_dead_letter_message_when_handler_fails(
    rabbit_url: str, type_mapper: TypeMapper, envelope_factory: MessageEnvelopeFactory
) -> None:
    options = _rabbit_options(rabbit_url)
    codec = _codec(type_mapper)
    type_mapper.register(LiveInvoicePaid)
    recorder = FailingRecorder()
    consumer = MessageConsumer(
        codec=codec,
        scope_factory=recorder.scope,
        metadata_accessor=ContextVarMessageMetadataAccessor(),
        options=MessagingOptions(),
    )
    broker = create_rabbit_broker(options)
    topology = MessageTopology()
    subscribe_to_primary_exchange(broker, consumer, topology, LiveInvoicePaid, "live_failing")
    publisher = FastStreamDirectPublisher(broker, codec, options)
    envelope = envelope_factory.create(LiveInvoicePaid(invoice_id=99))

    async with MessagingHost(rabbit=broker, outbox=None, topology=topology, options=options):
        await publisher.publish(envelope)
        dead_letter = await asyncio.wait_for(
            _next_dead_letter(rabbit_url, "live_failing.dead_letter"), WAIT_SECONDS
        )

    assert b"99" in dead_letter.body


async def should_relay_after_commit_and_never_after_rollback_when_using_the_outbox(
    rabbit_url: str,
    postgres_url: str,
    type_mapper: TypeMapper,
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    options = _rabbit_options(rabbit_url)
    messaging = MessagingOptions(
        outbox_min_fetch_interval_seconds=0.1, outbox_max_fetch_interval_seconds=0.2
    )
    codec = _codec(type_mapper)
    type_mapper.register(LiveInvoicePaid)
    type_mapper.register(LiveRunPayroll)
    recorder = Recorder()
    consumer = MessageConsumer(
        codec=codec,
        scope_factory=recorder.scope,
        metadata_accessor=ContextVarMessageMetadataAccessor(),
        options=messaging,
    )
    engine = create_async_engine(postgres_url)
    schema = MessagingSchema(messaging)
    await schema.create_all(engine)
    outbox = create_outbox_broker(engine, schema)
    rabbit = create_rabbit_broker(options)
    topology = MessageTopology()
    subscribe_to_primary_exchange(rabbit, consumer, topology, LiveInvoicePaid, "live_outbox")
    register_outbox_subscribers(
        outbox,
        relay=OutboxRelay(FastStreamDirectPublisher(rabbit, codec, options)),
        consumer=consumer,
        options=messaging,
    )

    def store(session: AsyncSession) -> OutboxMessagePersistenceService:
        return OutboxMessagePersistenceService(
            session=session,
            broker=outbox,
            codec=codec,
            envelope_factory=envelope_factory,
            schema=schema,
        )

    try:
        async with MessagingHost(rabbit=rabbit, outbox=outbox, topology=topology, options=options):
            async with AsyncSession(engine) as session:
                service = store(session)
                await service.add_publish_message(
                    envelope_factory.create(LiveInvoicePaid(invoice_id=1))
                )
                await session.rollback()
            await asyncio.sleep(1.5)
            assert recorder.events.empty()

            async with AsyncSession(engine) as session:
                service = store(session)
                await service.add_publish_message(
                    envelope_factory.create(LiveInvoicePaid(invoice_id=2))
                )
                await service.add_internal_message(LiveRunPayroll(month=5))
                await session.commit()

            relayed = await asyncio.wait_for(recorder.events.get(), WAIT_SECONDS)
            command = await asyncio.wait_for(recorder.commands.get(), WAIT_SECONDS)
    finally:
        await engine.dispose()

    assert relayed == LiveInvoicePaid(invoice_id=2)
    assert command == LiveRunPayroll(month=5)
