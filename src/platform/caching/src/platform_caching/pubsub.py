"""Redis pub/sub for cross-instance notifications."""

import asyncio
from collections.abc import Awaitable, Callable
from logging import getLogger

from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

from platform_core.naming import underscore
from platform_serialization import PrimitiveSerializer, SerializationException

logger = getLogger(__name__)

_POLL_SECONDS = 0.1


def channel_for(message_type: type) -> str:
    """Default channel for a message type: ``OrderPlaced`` -> ``order_placed_channel``."""
    return f"{underscore(message_type)}_channel"


class RedisPubSubService:
    """Publishes serialized messages and runs handlers for subscribed message types."""

    def __init__(self, client: Redis, serializer: PrimitiveSerializer) -> None:
        self._client = client
        self._serializer = serializer
        self._tasks: set[asyncio.Task[None]] = set()

    async def publish(self, message: object, *, channel: str | None = None) -> None:
        target = channel or channel_for(type(message))
        await self._client.publish(target, self._serializer.serialize(message))

    async def subscribe[T](
        self,
        message_type: type[T],
        handler: Callable[[T], Awaitable[None]],
        *,
        channel: str | None = None,
    ) -> Callable[[], Awaitable[None]]:
        """Starts listening and returns an async callable that cancels the subscription."""
        pubsub = self._client.pubsub()
        await pubsub.subscribe(channel or channel_for(message_type))
        task = asyncio.create_task(self._listen(pubsub, message_type, handler))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

        async def unsubscribe() -> None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        return unsubscribe

    async def close(self) -> None:
        """Cancels every active subscription."""
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _listen[T](
        self, pubsub: PubSub, message_type: type[T], handler: Callable[[T], Awaitable[None]]
    ) -> None:
        try:
            while True:
                raw = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=_POLL_SECONDS
                )
                if raw is None:
                    await asyncio.sleep(0)
                    continue
                await self._dispatch(raw["data"], message_type, handler)
        except asyncio.CancelledError:
            raise
        except RedisError:
            logger.exception("Pub/sub listener for %s stopped", message_type.__name__)
        finally:
            await pubsub.aclose()

    async def _dispatch[T](
        self, data: bytes, message_type: type[T], handler: Callable[[T], Awaitable[None]]
    ) -> None:
        try:
            message = self._serializer.deserialize(data, message_type)
        except SerializationException:
            logger.warning("Ignoring undecodable %s message", message_type.__name__)
            return
        try:
            await handler(message)
        except Exception:
            logger.exception("Pub/sub handler failed for %s", message_type.__name__)
