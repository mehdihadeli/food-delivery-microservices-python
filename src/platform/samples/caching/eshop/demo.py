"""Caches restaurant menus, reads them back, and invalidates by restaurant tag."""

import asyncio
from datetime import timedelta
from logging import getLogger
from uuid import uuid4

from redis.asyncio import Redis

from platform_caching import CacheOptions, LocalCache, RedisCacheStore, cache_key

logger = getLogger(__name__)

MENU_TTL_SECONDS = 300.0


def menu_key(restaurant_id: str) -> str:
    return cache_key("menu", restaurant_id)


async def _run_live() -> None:
    url = CacheOptions().redis.connection_url
    if url is None:
        message = "CACHE_REDIS__CONNECTION_URL is not configured"
        raise ValueError(message)
    client = Redis.from_url(url.get_secret_value())
    store = RedisCacheStore(client, key_prefix=f"sample:{uuid4().hex}:")
    try:
        await store.set("menu", b"Margherita", ttl=timedelta(minutes=5), tags=["restaurant"])
        value = await store.get("menu")
        if value != b"Margherita":
            message = "Redis did not return the stored menu"
            raise RuntimeError(message)
        await store.remove_by_tags(["restaurant"])
        if await store.exists("menu"):
            message = "Redis did not invalidate the menu"
            raise RuntimeError(message)
        print("redis: menu stored, retrieved, and invalidated")  # noqa: T201
    finally:
        await client.aclose()


def run_live() -> None:
    asyncio.run(_run_live())


def run_demo() -> None:
    cache = LocalCache(maximum_entries=100)
    menus = {
        "pizza-palace": ["Margherita", "Quattro formaggi"],
        "sushi-bay": ["Salmon nigiri", "Dragon roll"],
    }
    for restaurant, items in menus.items():
        cache.set(
            menu_key(restaurant),
            items,
            ttl_seconds=MENU_TTL_SECONDS,
            tags=[f"restaurant:{restaurant}"],
        )

    for restaurant in ("pizza-palace", "unknown-diner"):
        hit = cache.get(menu_key(restaurant))
        print(f"get {restaurant}: {'HIT ' + str(hit) if hit is not None else 'MISS'}")  # noqa: T201

    cache.remove_by_tags(["restaurant:pizza-palace"])
    print(f"after invalidating pizza-palace, entries={len(cache)}")  # noqa: T201
    print(f"pizza-palace still cached: {cache.get(menu_key('pizza-palace')) is not None}")  # noqa: T201
    print(f"sushi-bay still cached: {cache.get(menu_key('sushi-bay')) is not None}")  # noqa: T201
    logger.info("Caching demo finished")
