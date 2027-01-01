"""Dishka provider wiring Redis, serialization, the hybrid cache, pub/sub and locks."""

from collections.abc import AsyncIterator

from dishka import Provider, Scope, provide
from redis.asyncio import Redis

from platform_abstractions.caching import CacheService, DistributedLockProvider, PubSubService
from platform_caching.behaviors import CachingBehavior, InvalidateCachingBehavior
from platform_caching.hybrid import HybridCacheService
from platform_caching.local import LocalCache
from platform_caching.lock import RedisDistributedLockProvider
from platform_caching.options import CacheOptions
from platform_caching.pubsub import RedisPubSubService
from platform_caching.redis_store import RedisCacheStore
from platform_serialization import PrimitiveSerializer, create_serializer


class CachingProvider(Provider):
    """Registers cache services. Without a Redis URL the cache is memory-only (L1)."""

    def __init__(self, options: CacheOptions | None = None) -> None:
        super().__init__()
        self._options = options or CacheOptions()

    @provide(scope=Scope.APP)
    def options(self) -> CacheOptions:
        return self._options

    @provide(scope=Scope.APP)
    async def redis(self, options: CacheOptions) -> AsyncIterator[Redis | None]:
        url = options.redis.connection_url
        if url is None:
            yield None
            return
        client = Redis.from_url(url.get_secret_value())
        try:
            yield client
        finally:
            await client.aclose()

    @provide(scope=Scope.APP)
    def serializer(self, options: CacheOptions) -> PrimitiveSerializer:
        return create_serializer(options.serialization_type.value)

    @provide(scope=Scope.APP)
    def cache_service(
        self, options: CacheOptions, serializer: PrimitiveSerializer, client: Redis | None
    ) -> CacheService:
        store = (
            None
            if client is None
            else RedisCacheStore(client, key_prefix=options.default_cache_prefix)
        )
        return HybridCacheService(
            options=options,
            serializer=serializer,
            local=LocalCache(maximum_entries=options.maximum_local_entries),
            store=store,
        )

    @provide(scope=Scope.APP)
    def pubsub(self, client: Redis | None, serializer: PrimitiveSerializer) -> PubSubService | None:
        return None if client is None else RedisPubSubService(client, serializer)

    @provide(scope=Scope.APP)
    def locks(self, client: Redis | None) -> DistributedLockProvider | None:
        return None if client is None else RedisDistributedLockProvider(client)

    caching_behavior = provide(CachingBehavior, scope=Scope.REQUEST)
    invalidate_behavior = provide(InvalidateCachingBehavior, scope=Scope.REQUEST)
