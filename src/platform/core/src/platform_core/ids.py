"""Identifier generators."""

import time
from threading import Lock
from uuid import UUID

from uuid_utils.compat import uuid7

_WORKER_BITS = 10
_SEQUENCE_BITS = 12
_MAX_WORKER = (1 << _WORKER_BITS) - 1
_MAX_SEQUENCE = (1 << _SEQUENCE_BITS) - 1
# 2024-01-01T00:00:00Z keeps the 41-bit timestamp usable for roughly 69 years.
_EPOCH_MS = 1_704_067_200_000


class SnowflakeIdGenerator:
    """Generates sortable 63-bit integer ids: 41-bit time, 10-bit worker, 12-bit sequence.

    Ids are strictly increasing per worker. Give every process a distinct `worker_id`
    (0-1023), otherwise two workers can produce the same id in the same millisecond.
    """

    def __init__(self, worker_id: int = 0) -> None:
        if not 0 <= worker_id <= _MAX_WORKER:
            message = f"worker_id must be between 0 and {_MAX_WORKER}."
            raise ValueError(message)
        self._worker_id = worker_id
        self._last_ms = -1
        self._sequence = 0
        self._lock = Lock()

    def new_id(self) -> int:
        with self._lock:
            now = self._now_ms()
            # A backwards clock must not reuse older timestamps, so keep issuing from the last one.
            now = max(now, self._last_ms)
            if now == self._last_ms:
                self._sequence = (self._sequence + 1) & _MAX_SEQUENCE
                if self._sequence == 0:
                    now = self._wait_next_ms(self._last_ms)
            else:
                self._sequence = 0
            self._last_ms = now
            return (
                ((now - _EPOCH_MS) << (_WORKER_BITS + _SEQUENCE_BITS))
                | (self._worker_id << _SEQUENCE_BITS)
                | self._sequence
            )

    @staticmethod
    def _now_ms() -> int:
        return time.time_ns() // 1_000_000

    def _wait_next_ms(self, last_ms: int) -> int:
        current = self._now_ms()
        while current <= last_ms:
            current = self._now_ms()
        return current


class Uuid7Generator:
    """Generates time-ordered UUIDv7 values, friendly to B-tree indexes."""

    def new_id(self) -> UUID:
        return uuid7()
