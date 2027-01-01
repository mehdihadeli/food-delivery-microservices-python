"""Caching contracts."""

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Protocol

DEFAULT_CACHE_PREFIX = "ch_"


class CacheSerializationType(StrEnum):
    JSON = "json"
    MESSAGE_PACK = "message_pack"


@dataclass(frozen=True, slots=True)
class CacheEntryOptions:
    """Per-entry lifetimes and tags. `None` lifetimes use the configured defaults."""

    expiration: timedelta | None = None
    local_expiration: timedelta | None = None
    tags: frozenset[str] = frozenset()


class CacheRequest(ABC):
    """A request whose response is cached by the caching behavior."""

    @property
    @abstractmethod
    def cache_key(self) -> str: ...

    @property
    def absolute_expiration(self) -> timedelta | None:
        """Distributed (L2) lifetime. `None` uses the configured default."""
        return None

    @property
    def local_expiration(self) -> timedelta | None:
        """In-memory (L1) lifetime. `None` uses the configured default."""
        return None

    @property
    def tags(self) -> frozenset[str]:
        """Tags that can later be used to remove the entry in bulk."""
        return frozenset()


class InvalidateCacheRequest(ABC):
    """A request that evicts cache entries after it succeeds."""

    @property
    @abstractmethod
    def cache_keys(self) -> Iterable[str]: ...

    @property
    def cache_tags(self) -> Iterable[str]:
        return ()


class CacheService(Protocol):
    async def get[T](self, key: str, value_type: type[T]) -> T | None: ...

    async def get_or_create[T](
        self,
        key: str,
        factory: Callable[[], Awaitable[T]],
        value_type: type[T],
        options: CacheEntryOptions | None = None,
    ) -> T: ...

    async def set(
        self,
        key: str,
        value: object,
        options: CacheEntryOptions | None = None,
    ) -> None: ...

    async def exists(self, key: str) -> bool: ...

    async def remove(self, key: str) -> None: ...

    async def remove_by_tags(self, tags: Iterable[str]) -> None: ...


class PubSubService(Protocol):
    async def publish(self, message: object) -> None: ...

    async def subscribe[T](
        self,
        message_type: type[T],
        handler: Callable[[T], Awaitable[None]],
    ) -> Callable[[], Awaitable[None]]:
        """Registers `handler` and returns an async callable that cancels the subscription."""
        ...


class DistributedLockProvider(Protocol):
    def acquire(
        self,
        key: str,
        *,
        lease: timedelta,
        wait: timedelta | None = None,
    ) -> AbstractAsyncContextManager[None]:
        """Holds the named lock for the duration of the context."""
        ...
