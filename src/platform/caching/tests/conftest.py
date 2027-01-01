from collections.abc import AsyncIterator, Iterator

import pytest
from fakeredis import FakeAsyncRedis

from platform_caching import CacheOptions, HybridCacheService, LocalCache, RedisCacheStore
from platform_core.mediator import reset_mediator_registry
from platform_serialization import JsonSerializer


@pytest.fixture(autouse=True)
def _reset_mediator() -> Iterator[None]:
    reset_mediator_registry()
    yield
    reset_mediator_registry()


@pytest.fixture
async def redis_client() -> AsyncIterator[FakeAsyncRedis]:
    client = FakeAsyncRedis()
    yield client
    await client.flushall()
    await client.aclose()


@pytest.fixture
def options() -> CacheOptions:
    return CacheOptions()


@pytest.fixture
def local_cache() -> LocalCache:
    return LocalCache()


@pytest.fixture
def store(redis_client: FakeAsyncRedis) -> RedisCacheStore:
    return RedisCacheStore(redis_client, key_prefix="t:")


@pytest.fixture
def cache(
    options: CacheOptions, store: RedisCacheStore, local_cache: LocalCache
) -> HybridCacheService:
    return HybridCacheService(
        options=options, serializer=JsonSerializer(), local=local_cache, store=store
    )
