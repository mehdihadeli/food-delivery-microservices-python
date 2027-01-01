"""Mediator behaviors for query caching and cache invalidation."""

from collections.abc import Awaitable, Callable
from logging import getLogger
from typing import Any, cast

from platform_abstractions.caching import (
    CacheEntryOptions,
    CacheRequest,
    CacheService,
    InvalidateCacheRequest,
)
from platform_core.generics import response_type_of

logger = getLogger(__name__)


class CachingBehavior:
    """Serves ``CacheRequest`` responses from the cache and stores misses.

    The response type is read from the request's ``Query[T]``/``Command[T]`` base. Requests that
    do not declare it skip caching (with a warning) rather than risk returning wrong shapes.
    """

    def __init__(self, cache_service: CacheService) -> None:
        self._cache = cache_service

    async def handle(self, request: Any, call_next: Callable[[], Awaitable[Any]]) -> Any:  # noqa: ANN401
        if not isinstance(request, CacheRequest):
            return await call_next()
        response_type = response_type_of(type(request))
        if response_type is None:
            logger.warning("%s has no declared response type; not cached", type(request).__name__)
            return await call_next()
        key = request.cache_key
        cached = await self._cache.get(key, cast("type[Any]", response_type))
        if cached is not None:
            logger.debug("Cache hit for %s (key %s)", type(request).__name__, key)
            return cached
        response = await call_next()
        if response is not None:
            await self._cache.set(
                key,
                response,
                CacheEntryOptions(
                    expiration=request.absolute_expiration,
                    local_expiration=request.local_expiration,
                    tags=request.tags,
                ),
            )
            logger.debug("Cached response for %s (key %s)", type(request).__name__, key)
        return response


class InvalidateCachingBehavior:
    """Evicts the declared keys and tags after the handler succeeds."""

    def __init__(self, cache_service: CacheService) -> None:
        self._cache = cache_service

    async def handle(self, request: Any, call_next: Callable[[], Awaitable[Any]]) -> Any:  # noqa: ANN401
        if not isinstance(request, InvalidateCacheRequest):
            return await call_next()
        keys = list(request.cache_keys)
        tags = list(request.cache_tags)
        response = await call_next()
        for key in keys:
            await self._cache.remove(key)
            logger.debug("Invalidated cache key %s", key)
        if tags:
            await self._cache.remove_by_tags(tags)
            logger.debug("Invalidated cache tags %s", tags)
        return response
