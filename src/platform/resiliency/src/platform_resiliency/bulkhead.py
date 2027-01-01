"""Bulkhead isolation: bounded concurrency with a bounded waiting queue."""

import asyncio
from types import TracebackType
from typing import Self

from platform_resiliency.errors import BulkheadRejectedException


class Bulkhead:
    """Limits parallel executions; excess callers wait, and past the queue limit are rejected."""

    def __init__(self, *, name: str, max_parallelization: int, max_queuing_actions: int) -> None:
        self._name = name
        self._max_queuing = max_queuing_actions
        self._slots = asyncio.Semaphore(max_parallelization)
        self._queued = 0

    @property
    def queued(self) -> int:
        """Number of callers currently waiting for a slot."""
        return self._queued

    async def __aenter__(self) -> Self:
        if not self._slots.locked():
            await self._slots.acquire()
            return self
        if self._queued >= self._max_queuing:
            raise BulkheadRejectedException(self._name)
        self._queued += 1
        try:
            await self._slots.acquire()
        finally:
            self._queued -= 1
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._slots.release()
