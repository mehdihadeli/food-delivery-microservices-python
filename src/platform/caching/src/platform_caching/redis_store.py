"""Redis (L2) byte store with tag support."""

from collections.abc import Iterable
from datetime import timedelta
from logging import getLogger

from redis.asyncio import Redis

logger = getLogger(__name__)

_TAG_PREFIX = "tag:"


class RedisCacheStore:
    """Stores serialized values with a TTL and tracks tag membership in Redis sets.

    Tag sets expire slightly after the longest entry they reference, so they never outlive
    their data for long. Stale members (entries that expired on their own) are harmless: removing
    a missing key is a no-op.
    """

    def __init__(self, client: Redis, *, key_prefix: str = "") -> None:
        self._client = client
        self._key_prefix = key_prefix

    def _key(self, key: str) -> str:
        return f"{self._key_prefix}{key}"

    def _tag_key(self, tag: str) -> str:
        return f"{self._key_prefix}{_TAG_PREFIX}{tag}"

    async def get(self, key: str) -> bytes | None:
        value = await self._client.get(self._key(key))
        return value if isinstance(value, bytes) else None

    async def exists(self, key: str) -> bool:
        return bool(await self._client.exists(self._key(key)))

    async def set(
        self, key: str, value: bytes, *, ttl: timedelta, tags: Iterable[str] = ()
    ) -> None:
        full_key = self._key(key)
        milliseconds = max(1, int(ttl.total_seconds() * 1000))
        async with self._client.pipeline(transaction=True) as pipe:
            pipe.set(full_key, value, px=milliseconds)
            for tag in tags:
                tag_key = self._tag_key(tag)
                pipe.sadd(tag_key, full_key)
                pipe.pexpire(tag_key, milliseconds + 60_000, gt=True)
            await pipe.execute()

    async def remove(self, key: str) -> None:
        await self._client.delete(self._key(key))

    async def remove_by_tags(self, tags: Iterable[str]) -> None:
        for tag in tags:
            tag_key = self._tag_key(tag)
            members = await self._client.smembers(tag_key)
            if members:
                await self._client.delete(*members)
            await self._client.delete(tag_key)
            logger.debug("Removed %d cache entries tagged '%s'", len(members), tag)
