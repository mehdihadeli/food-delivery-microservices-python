import aio_pika
import pytest

from platform_messaging.addressing import primary_exchange_name, routing_key_of
from platform_testing import MessageSpy, RabbitMqFixture


class OrderPlaced:
    """A message type published by the test; the spy derives its exchange from the name."""


class OrderCancelled:
    """A second message type the spy is not subscribed to."""


async def _publish(url: str, message_type: type, body: bytes) -> None:
    connection = await aio_pika.connect_robust(url)
    try:
        channel = await connection.channel()
        name = routing_key_of(message_type)
        exchange = await channel.declare_exchange(
            primary_exchange_name(name), aio_pika.ExchangeType.DIRECT, durable=True
        )
        await exchange.publish(
            aio_pika.Message(body=body, message_id="m-1", headers={"k": "v"}), routing_key=name
        )
    finally:
        await connection.close()


async def should_receive_published_message_when_spy_is_started_before_publishing(
    rabbitmq_container: RabbitMqFixture,
) -> None:
    url = rabbitmq_container.connection_string

    async with MessageSpy(url, [OrderPlaced]) as spy:
        await _publish(url, OrderPlaced, b'{"order_id": 7}')

        message = await spy.should_receive(
            OrderPlaced, lambda body: body["order_id"] == 7, timeout=10
        )

    assert message.json() == {"order_id": 7}
    assert message.message_id == "m-1"
    assert message.headers["k"] == "v"
    assert spy.of(OrderPlaced) == [message]


async def should_time_out_when_no_matching_message_arrives(
    rabbitmq_container: RabbitMqFixture,
) -> None:
    url = rabbitmq_container.connection_string

    async with MessageSpy(url, [OrderPlaced]) as spy:
        await _publish(url, OrderPlaced, b'{"order_id": 1}')

        with pytest.raises(TimeoutError):
            await spy.should_receive(OrderPlaced, lambda body: body["order_id"] == 2, timeout=1)


async def should_not_see_unsubscribed_type_when_another_type_is_published(
    rabbitmq_container: RabbitMqFixture,
) -> None:
    url = rabbitmq_container.connection_string

    async with MessageSpy(url, [OrderPlaced]) as spy:
        await _publish(url, OrderCancelled, b"{}")

        await spy.should_not_receive(OrderCancelled, within=0.5)

    assert spy.received == []


async def should_fail_when_message_arrives_but_none_was_expected(
    rabbitmq_container: RabbitMqFixture,
) -> None:
    url = rabbitmq_container.connection_string

    async with MessageSpy(url, [OrderPlaced]) as spy:
        await _publish(url, OrderPlaced, b"{}")
        await spy.should_receive(OrderPlaced, timeout=10)

        with pytest.raises(AssertionError):
            await spy.should_not_receive(OrderPlaced, within=0.1)
