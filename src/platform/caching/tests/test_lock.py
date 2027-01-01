import asyncio
from datetime import timedelta

import pytest
from fakeredis import FakeAsyncRedis

from platform_caching import LockNotAcquiredException, RedisDistributedLockProvider


async def should_hold_and_release_lock_when_context_exits(redis_client: FakeAsyncRedis) -> None:
    locks = RedisDistributedLockProvider(redis_client)

    async with locks.acquire("job", lease=timedelta(seconds=5)):
        assert await redis_client.exists("lock:job") == 1

    assert await redis_client.exists("lock:job") == 0


async def should_release_lock_when_body_raises(redis_client: FakeAsyncRedis) -> None:
    locks = RedisDistributedLockProvider(redis_client)

    with pytest.raises(RuntimeError):
        async with locks.acquire("job", lease=timedelta(seconds=5)):
            raise RuntimeError

    assert await redis_client.exists("lock:job") == 0


async def should_raise_conflict_when_lock_is_held_and_not_waiting(
    redis_client: FakeAsyncRedis,
) -> None:
    locks = RedisDistributedLockProvider(redis_client)

    async with locks.acquire("job", lease=timedelta(seconds=5)):
        with pytest.raises(LockNotAcquiredException) as error:
            async with locks.acquire("job", lease=timedelta(seconds=5)):
                pytest.fail("must not be acquired")

    assert error.value.status_code == 409


async def should_acquire_after_wait_when_holder_releases(redis_client: FakeAsyncRedis) -> None:
    locks = RedisDistributedLockProvider(redis_client)
    order: list[str] = []

    async def holder() -> None:
        async with locks.acquire("job", lease=timedelta(seconds=5)):
            order.append("holder")
            await asyncio.sleep(0.15)

    task = asyncio.create_task(holder())
    await asyncio.sleep(0.05)
    async with locks.acquire("job", lease=timedelta(seconds=5), wait=timedelta(seconds=2)):
        order.append("waiter")
    await task

    assert order == ["holder", "waiter"]


async def should_time_out_when_wait_elapses(redis_client: FakeAsyncRedis) -> None:
    locks = RedisDistributedLockProvider(redis_client)

    async with locks.acquire("job", lease=timedelta(seconds=5)):
        with pytest.raises(LockNotAcquiredException):
            async with locks.acquire(
                "job", lease=timedelta(seconds=5), wait=timedelta(milliseconds=120)
            ):
                pytest.fail("must not be acquired")


async def should_not_release_foreign_lock_when_lease_expired(redis_client: FakeAsyncRedis) -> None:
    locks = RedisDistributedLockProvider(redis_client)

    async with locks.acquire("job", lease=timedelta(seconds=5)):
        await redis_client.set("lock:job", "someone-else")

    assert await redis_client.get("lock:job") == b"someone-else"
