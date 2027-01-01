"""Redis distributed lock (single-instance ``SET NX PX`` with owner token)."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta
from logging import getLogger
from time import monotonic
from uuid import uuid4

from redis.asyncio import Redis
from redis.exceptions import WatchError

from platform_core.exceptions import ConflictException

logger = getLogger(__name__)

_RETRY_SECONDS = 0.05


class LockNotAcquiredException(ConflictException):
    """The lock is held by someone else and could not be acquired in time."""


class RedisDistributedLockProvider:
    """`DistributedLockProvider` backed by Redis.

    The lease bounds how long a crashed holder can block others; a holder that outlives its
    lease loses exclusivity, so keep critical sections shorter than the lease.
    """

    def __init__(self, client: Redis, *, key_prefix: str = "lock:") -> None:
        self._client = client
        self._key_prefix = key_prefix

    @asynccontextmanager
    async def acquire(
        self, key: str, *, lease: timedelta, wait: timedelta | None = None
    ) -> AsyncGenerator[None]:
        """Holds the lock for the context; waits up to ``wait`` (no waiting when ``None``)."""
        lock_key = f"{self._key_prefix}{key}"
        token = uuid4().hex
        await self._acquire(lock_key, token, lease, wait)
        try:
            yield
        finally:
            await self._release(lock_key, token)

    async def _acquire(
        self, lock_key: str, token: str, lease: timedelta, wait: timedelta | None
    ) -> None:
        deadline = monotonic() + (wait.total_seconds() if wait else 0)
        px = max(1, int(lease.total_seconds() * 1000))
        while True:
            if await self._client.set(lock_key, token, nx=True, px=px):
                return
            if monotonic() >= deadline:
                message = f"Could not acquire lock '{lock_key}'."
                raise LockNotAcquiredException(message)
            await asyncio.sleep(_RETRY_SECONDS)

    async def _release(self, lock_key: str, token: str) -> None:
        """Deletes the lock only when it still belongs to this holder (WATCH-guarded)."""
        async with self._client.pipeline(transaction=True) as pipe:
            try:
                await pipe.watch(lock_key)
                current = await pipe.get(lock_key)
                owner = current.decode() if isinstance(current, bytes) else current
                if owner == token:
                    pipe.multi()
                    pipe.delete(lock_key)
                    await pipe.execute()
                else:
                    logger.warning("Lock '%s' expired or changed owner before release", lock_key)
            except WatchError:
                logger.warning("Lock '%s' changed while releasing", lock_key)
