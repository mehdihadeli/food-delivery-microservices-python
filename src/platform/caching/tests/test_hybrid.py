import asyncio
from dataclasses import dataclass
from datetime import timedelta

import pytest
from fakeredis import FakeAsyncRedis
from redis.exceptions import ConnectionError as RedisConnectionError

from platform_abstractions.caching import CacheEntryOptions
from platform_caching import CacheOptions, HybridCacheService, LocalCache, RedisCacheStore
from platform_serialization import JsonSerializer, MessagePackSerializer, PrimitiveSerializer


@dataclass
class Product:
    id: int
    name: str


class Counter:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self) -> Product:
        self.calls += 1
        await asyncio.sleep(0)
        return Product(id=1, name="tea")


async def should_return_none_when_key_is_missing(cache: HybridCacheService) -> None:
    assert await cache.get("missing", Product) is None
    assert not await cache.exists("missing")


async def should_run_factory_once_when_value_is_cached(cache: HybridCacheService) -> None:
    factory = Counter()

    first = await cache.get_or_create("p", factory, Product)
    second = await cache.get_or_create("p", factory, Product)

    assert first == second == Product(id=1, name="tea")
    assert factory.calls == 1


async def should_populate_local_cache_when_value_is_found_in_redis(
    cache: HybridCacheService, local_cache: LocalCache
) -> None:
    await cache.set("p", Product(id=2, name="coffee"))
    local_cache.clear()

    restored = await cache.get("p", Product)

    assert restored == Product(id=2, name="coffee")
    assert local_cache.get("p") == restored


async def should_share_values_between_instances_when_using_same_redis(
    redis_client: FakeAsyncRedis, options: CacheOptions
) -> None:
    def make() -> HybridCacheService:
        return HybridCacheService(
            options=options,
            serializer=JsonSerializer(),
            store=RedisCacheStore(redis_client, key_prefix="t:"),
        )

    await make().set("p", Product(id=3, name="milk"))

    assert await make().get("p", Product) == Product(id=3, name="milk")


@pytest.mark.parametrize("serializer", [JsonSerializer(), MessagePackSerializer()])
async def should_round_trip_through_redis_when_using_serializer(
    redis_client: FakeAsyncRedis, options: CacheOptions, serializer: PrimitiveSerializer
) -> None:
    cache = HybridCacheService(
        options=options, serializer=serializer, store=RedisCacheStore(redis_client)
    )
    await cache.set("p", Product(id=4, name="rice"))
    cache.local.clear()

    assert await cache.get("p", Product) == Product(id=4, name="rice")


async def should_set_redis_ttl_when_expiration_is_given(
    cache: HybridCacheService, redis_client: FakeAsyncRedis
) -> None:
    await cache.set(
        "p", Product(id=1, name="x"), CacheEntryOptions(expiration=timedelta(seconds=90))
    )

    ttl = await redis_client.pttl("t:p")

    assert 80_000 < ttl <= 90_000


async def should_use_default_expiration_when_none_is_given(
    cache: HybridCacheService, redis_client: FakeAsyncRedis
) -> None:
    await cache.set("p", Product(id=1, name="x"))

    assert 1_700_000 < await redis_client.pttl("t:p") <= 1_800_000


async def should_run_factory_once_when_called_concurrently(cache: HybridCacheService) -> None:
    factory = Counter()

    results = await asyncio.gather(*(cache.get_or_create("p", factory, Product) for _ in range(10)))

    assert factory.calls == 1
    assert all(result == Product(id=1, name="tea") for result in results)


async def should_remove_entry_from_both_levels_when_removing(
    cache: HybridCacheService, redis_client: FakeAsyncRedis
) -> None:
    await cache.set("p", Product(id=1, name="x"))

    await cache.remove("p")

    assert await cache.get("p", Product) is None
    assert await redis_client.exists("t:p") == 0


async def should_remove_tagged_entries_from_both_levels_when_removing_by_tag(
    cache: HybridCacheService, redis_client: FakeAsyncRedis
) -> None:
    tagged = CacheEntryOptions(tags=frozenset({"products"}))
    await cache.set("a", Product(id=1, name="a"), tagged)
    await cache.set("b", Product(id=2, name="b"), tagged)
    await cache.set("c", Product(id=3, name="c"))

    await cache.remove_by_tags(["products"])

    assert await cache.get("a", Product) is None
    assert await cache.get("b", Product) is None
    assert await cache.get("c", Product) == Product(id=3, name="c")
    assert await redis_client.exists("t:tag:products") == 0


async def should_not_cache_none_when_factory_returns_none(cache: HybridCacheService) -> None:
    async def factory() -> Product | None:
        return None

    assert await cache.get_or_create("p", factory, Product | None) is None  # ty: ignore[invalid-argument-type]
    assert not await cache.exists("p")


async def should_bypass_cache_when_key_is_too_long(store: RedisCacheStore) -> None:
    cache = HybridCacheService(
        options=CacheOptions(maximum_key_length=5), serializer=JsonSerializer(), store=store
    )
    factory = Counter()

    await cache.get_or_create("too-long-key", factory, Product)
    await cache.get_or_create("too-long-key", factory, Product)

    assert factory.calls == 2
    assert await cache.get("too-long-key", Product) is None
    assert not await cache.exists("too-long-key")


async def should_keep_value_only_local_when_payload_exceeds_limit(
    store: RedisCacheStore, redis_client: FakeAsyncRedis
) -> None:
    cache = HybridCacheService(
        options=CacheOptions(maximum_payload_bytes=10), serializer=JsonSerializer(), store=store
    )

    await cache.set("p", Product(id=1, name="a very long product name"))

    assert await redis_client.exists("t:p") == 0
    assert await cache.get("p", Product) == Product(id=1, name="a very long product name")


async def should_drop_entry_when_redis_payload_cannot_be_decoded(
    cache: HybridCacheService, redis_client: FakeAsyncRedis
) -> None:
    await redis_client.set("t:p", b"not json")

    assert await cache.get("p", Product) is None
    assert await redis_client.exists("t:p") == 0


async def should_work_memory_only_when_no_store_is_configured(options: CacheOptions) -> None:
    cache = HybridCacheService(options=options, serializer=JsonSerializer())

    await cache.set("p", Product(id=1, name="x"), CacheEntryOptions(tags=frozenset({"t"})))
    assert await cache.exists("p")

    await cache.remove_by_tags(["t"])
    await cache.remove("p")
    assert not await cache.exists("p")


class BrokenStore(RedisCacheStore):
    async def get(self, key: str) -> bytes | None:
        raise RedisConnectionError

    async def exists(self, key: str) -> bool:
        raise RedisConnectionError

    async def set(self, key: str, value: bytes, **_: object) -> None:
        raise RedisConnectionError

    async def remove(self, key: str) -> None:
        raise RedisConnectionError

    async def remove_by_tags(self, tags: object) -> None:
        raise RedisConnectionError


async def should_not_fail_callers_when_redis_is_unavailable(
    redis_client: FakeAsyncRedis, options: CacheOptions
) -> None:
    cache = HybridCacheService(
        options=options, serializer=JsonSerializer(), store=BrokenStore(redis_client)
    )
    factory = Counter()

    assert await cache.get_or_create("p", factory, Product) == Product(id=1, name="tea")
    assert await cache.get("p", Product) == Product(id=1, name="tea")
    assert await cache.exists("p")
    await cache.remove("p")
    await cache.remove_by_tags(["x"])
    assert not await cache.exists("p")
    assert await cache.get("other", Product) is None
    assert not await cache.exists("other")
