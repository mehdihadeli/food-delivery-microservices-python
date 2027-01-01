"""Two-level cache: memory first, Redis second, factory last."""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from datetime import timedelta
from logging import getLogger
from typing import cast

from redis.exceptions import RedisError

from platform_abstractions.caching import CacheEntryOptions
from platform_caching.local import LocalCache
from platform_caching.options import CacheOptions
from platform_caching.redis_store import RedisCacheStore
from platform_serialization import PrimitiveSerializer, SerializationException

logger = getLogger(__name__)


class HybridCacheService:
    """`CacheService` combining `LocalCache` (L1) and `RedisCacheStore` (L2).

    Mirrors .NET ``HybridCache`` behavior:

    * ``get_or_create`` is stampede-protected per key inside one process.
    * Keys longer than ``maximum_key_length`` and payloads larger than
      ``maximum_payload_bytes`` bypass caching instead of failing the request.
    * A broken Redis never fails callers: errors are logged and the factory result is returned.
    """

    def __init__(
        self,
        *,
        options: CacheOptions,
        serializer: PrimitiveSerializer,
        local: LocalCache | None = None,
        store: RedisCacheStore | None = None,
    ) -> None:
        self._options = options
        self._serializer = serializer
        self._local = (
            local
            if local is not None
            else LocalCache(maximum_entries=options.maximum_local_entries)
        )
        self._store = store
        self._key_locks: dict[str, asyncio.Lock] = {}

    @property
    def local(self) -> LocalCache:
        return self._local

    def _is_key_valid(self, key: str) -> bool:
        if not key or len(key) > self._options.maximum_key_length:
            logger.warning(
                "Cache key is empty or exceeds %d characters", self._options.maximum_key_length
            )
            return False
        return True

    async def get[T](self, key: str, value_type: type[T]) -> T | None:
        if not self._is_key_valid(key):
            return None
        local_value = self._local.get(key)
        if local_value is not None:
            return cast("T", local_value)
        payload = await self._read_remote(key)
        if payload is None:
            return None
        try:
            value = self._serializer.deserialize(payload, value_type)
        except SerializationException:
            logger.warning("Dropping undecodable cache entry '%s'", key)
            await self.remove(key)
            return None
        self._local.set(key, value, ttl_seconds=self._options.local_expiration.total_seconds())
        return value

    async def get_or_create[T](
        self,
        key: str,
        factory: Callable[[], Awaitable[T]],
        value_type: type[T],
        options: CacheEntryOptions | None = None,
    ) -> T:
        if not self._is_key_valid(key):
            return await factory()
        cached = await self.get(key, value_type)
        if cached is not None:
            return cached
        lock = self._key_locks.setdefault(key, asyncio.Lock())
        try:
            async with lock:
                cached = await self.get(key, value_type)
                if cached is not None:
                    return cached
                value = await factory()
                if value is not None:
                    await self.set(key, value, options)
                return value
        finally:
            if not lock.locked():
                self._key_locks.pop(key, None)

    async def set(self, key: str, value: object, options: CacheEntryOptions | None = None) -> None:
        if not self._is_key_valid(key) or value is None:
            return
        entry = options or CacheEntryOptions()
        local_ttl = entry.local_expiration or self._options.local_expiration
        remote_ttl = entry.expiration or self._options.expiration
        self._local.set(key, value, ttl_seconds=local_ttl.total_seconds(), tags=entry.tags)
        if self._store is None:
            return
        payload = self._serializer.serialize(value)
        if len(payload) > self._options.maximum_payload_bytes:
            logger.warning(
                "Cache entry '%s' is %d bytes (limit %d); not stored remotely",
                key,
                len(payload),
                self._options.maximum_payload_bytes,
            )
            return
        await self._write_remote(key, payload, remote_ttl, entry.tags)

    async def exists(self, key: str) -> bool:
        if not self._is_key_valid(key):
            return False
        if self._local.get(key) is not None:
            return True
        if self._store is None:
            return False
        try:
            return await self._store.exists(key)
        except (RedisError, OSError):
            logger.exception("Redis exists check failed for '%s'", key)
            return False

    async def remove(self, key: str) -> None:
        self._local.remove(key)
        if self._store is None:
            return
        try:
            await self._store.remove(key)
        except (RedisError, OSError):
            logger.exception("Redis remove failed for '%s'", key)

    async def remove_by_tags(self, tags: Iterable[str]) -> None:
        tag_list = list(tags)
        self._local.remove_by_tags(tag_list)
        if self._store is None:
            return
        try:
            await self._store.remove_by_tags(tag_list)
        except (RedisError, OSError):
            logger.exception("Redis tag removal failed for %s", tag_list)

    async def _read_remote(self, key: str) -> bytes | None:
        if self._store is None:
            return None
        try:
            return await self._store.get(key)
        except (RedisError, OSError):
            logger.exception("Redis read failed for '%s'", key)
            return None

    async def _write_remote(
        self, key: str, payload: bytes, ttl: timedelta, tags: frozenset[str]
    ) -> None:
        if self._store is None:
            return
        try:
            await self._store.set(key, payload, ttl=ttl, tags=tags)
        except (RedisError, OSError):
            logger.exception("Redis write failed for '%s'", key)
