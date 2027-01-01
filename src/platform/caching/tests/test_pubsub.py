import asyncio
from dataclasses import dataclass

from fakeredis import FakeAsyncRedis

from platform_caching import RedisPubSubService, channel_for
from platform_serialization import JsonSerializer


@dataclass
class PriceChanged:
    product_id: int
    price: float


async def _wait_for(received: list[PriceChanged], count: int) -> None:
    async with asyncio.timeout(3):
        while len(received) < count:  # noqa: ASYNC110
            await asyncio.sleep(0.01)


def should_derive_channel_from_message_type_name() -> None:
    assert channel_for(PriceChanged) == "price_changed_channel"


async def should_deliver_message_to_subscriber_when_published(
    redis_client: FakeAsyncRedis,
) -> None:
    service = RedisPubSubService(redis_client, JsonSerializer())
    received: list[PriceChanged] = []

    async def handler(message: PriceChanged) -> None:
        received.append(message)

    unsubscribe = await service.subscribe(PriceChanged, handler)
    await service.publish(PriceChanged(product_id=1, price=9.5))
    await _wait_for(received, 1)
    await unsubscribe()

    assert received == [PriceChanged(product_id=1, price=9.5)]


async def should_use_custom_channel_when_given(redis_client: FakeAsyncRedis) -> None:
    service = RedisPubSubService(redis_client, JsonSerializer())
    received: list[PriceChanged] = []

    async def handler(message: PriceChanged) -> None:
        received.append(message)

    unsubscribe = await service.subscribe(PriceChanged, handler, channel="custom")
    await service.publish(PriceChanged(product_id=2, price=1), channel="custom")
    await _wait_for(received, 1)
    await unsubscribe()

    assert received[0].product_id == 2


async def should_keep_listening_when_handler_raises(redis_client: FakeAsyncRedis) -> None:
    service = RedisPubSubService(redis_client, JsonSerializer())
    received: list[PriceChanged] = []

    async def handler(message: PriceChanged) -> None:
        if message.product_id == 1:
            raise RuntimeError
        received.append(message)

    unsubscribe = await service.subscribe(PriceChanged, handler)
    await service.publish(PriceChanged(product_id=1, price=1))
    await service.publish(PriceChanged(product_id=2, price=2))
    await _wait_for(received, 1)
    await unsubscribe()

    assert received[0].product_id == 2


async def should_ignore_undecodable_messages_when_listening(redis_client: FakeAsyncRedis) -> None:
    service = RedisPubSubService(redis_client, JsonSerializer())
    received: list[PriceChanged] = []

    async def handler(message: PriceChanged) -> None:
        received.append(message)

    unsubscribe = await service.subscribe(PriceChanged, handler)
    await redis_client.publish(channel_for(PriceChanged), b"garbage")
    await service.publish(PriceChanged(product_id=3, price=3))
    await _wait_for(received, 1)
    await unsubscribe()

    assert received[0].product_id == 3


async def should_stop_delivery_when_unsubscribed(redis_client: FakeAsyncRedis) -> None:
    service = RedisPubSubService(redis_client, JsonSerializer())
    received: list[PriceChanged] = []

    async def handler(message: PriceChanged) -> None:
        received.append(message)

    unsubscribe = await service.subscribe(PriceChanged, handler)
    await unsubscribe()
    await service.publish(PriceChanged(product_id=4, price=4))
    await asyncio.sleep(0.2)

    assert received == []


async def should_cancel_all_subscriptions_when_closed(redis_client: FakeAsyncRedis) -> None:
    service = RedisPubSubService(redis_client, JsonSerializer())

    async def handler(message: PriceChanged) -> None: ...

    await service.subscribe(PriceChanged, handler)
    await service.close()

    assert not service._tasks  # noqa: SLF001
