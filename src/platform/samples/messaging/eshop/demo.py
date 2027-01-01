"""Shows AMQP addressing and publishes an envelope to the null bus, so no broker is needed."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from logging import getLogger
from uuid import uuid4

from aio_pika import ExchangeType, connect

from platform_abstractions.messages import MessageEnvelope, MessageHeaders, MessageMetadata
from platform_core.type_mapper import TypeMapper
from platform_messaging import NullExternalEventBus, RabbitMqOptions, routing_key_of
from platform_messaging.host import MessagingHost
from platform_messaging.options import MessagingOptions
from platform_messaging.rabbit import FastStreamDirectPublisher, create_rabbit_broker
from platform_messaging.topology import MessageTopology
from platform_messaging.wire import WireCodec, WireMessage
from platform_serialization import JsonSerializer

logger = getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OrderPlacedIntegrationEvent:
    order_id: str


async def _run() -> None:
    rabbit = RabbitMqOptions(host="rabbitmq.local")
    print(f"amqp host: {rabbit.host}")  # noqa: T201
    print(f"routing key: {routing_key_of(OrderPlacedIntegrationEvent)}")  # noqa: T201

    messaging = MessagingOptions()
    print(f"outbox enabled: {messaging.outbox_enabled}, inbox enabled: {messaging.inbox_enabled}")  # noqa: T201

    envelope = MessageEnvelope(
        message=OrderPlacedIntegrationEvent(order_id="1001"),
        metadata=MessageMetadata(
            message_id=uuid4(),
            name="order_placed",
            type="OrderPlacedIntegrationEvent",
            created=datetime.now(UTC),
        ),
    )
    bus = NullExternalEventBus()
    await bus.publish_envelope(envelope)
    logger.info("Envelope handed to the null bus; no broker is contacted")
    print("published to null bus: dropped, messaging is disabled")  # noqa: T201


def run_demo() -> None:
    asyncio.run(_run())


async def _run_live() -> None:
    options = RabbitMqOptions()
    connection = await connect(options.amqp_url(), timeout=10)
    async with connection:
        channel = await connection.channel()
        exchange_name = f"platform-sample-order-{uuid4().hex}"
        exchange = await channel.declare_exchange(exchange_name, ExchangeType.DIRECT, durable=True)
        try:
            queue = await channel.declare_queue(exclusive=True)
            try:
                routing_key = "order_placed"
                await queue.bind(exchange, routing_key=routing_key)
                event = OrderPlacedIntegrationEvent(order_id=uuid4().hex)
                envelope = MessageEnvelope(
                    message=event,
                    metadata=MessageMetadata(
                        message_id=uuid4(),
                        name=routing_key,
                        type="OrderPlacedIntegrationEvent",
                        headers={
                            MessageHeaders.EXCHANGE_OR_TOPIC: exchange_name,
                            MessageHeaders.QUEUE: routing_key,
                        },
                    ),
                )
                mapper = TypeMapper()
                mapper.register(OrderPlacedIntegrationEvent)
                codec = WireCodec(JsonSerializer(), mapper)
                broker = create_rabbit_broker(options)
                async with MessagingHost(
                    rabbit=broker, outbox=None, topology=MessageTopology(), options=options
                ):
                    await FastStreamDirectPublisher(broker, codec, options).publish(envelope)
                    message = await queue.get(timeout=10)
                    received = codec.decode_as(
                        WireMessage(body=message.body), OrderPlacedIntegrationEvent
                    )
                    if received.message != event:
                        message_text = "RabbitMQ did not deliver the published order event"
                        raise RuntimeError(message_text)
                    await message.ack()
            finally:
                await queue.delete()
        finally:
            await exchange.delete(if_unused=True)
    print("rabbitmq: published and received order event")  # noqa: T201


def run_live() -> None:
    asyncio.run(_run_live())
