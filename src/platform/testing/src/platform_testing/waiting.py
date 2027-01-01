"""Waiting for asynchronous effects (outbox dispatch, consumers, background jobs)."""

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from typing import Any, cast

from platform_testing.constants import DEFAULT_TIMEOUT_SECONDS


async def wait_until[T](
    condition: Callable[[], T | Awaitable[T]],
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,  # noqa: ASYNC109 - a polling budget, not a cancel scope
    interval: float = 0.05,
    message: str = "the condition",
) -> T:
    """Polls `condition` until it returns a truthy value and returns that value.

    Raises:
        TimeoutError: When `timeout` seconds pass without a truthy result.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        result = condition()
        if inspect.isawaitable(result):
            result = await result
        if result:
            return cast("T", result)
        if loop.time() >= deadline:
            error = f"Timed out after {timeout}s waiting for {message}."
            raise TimeoutError(error)
        await asyncio.sleep(interval)


class Observer[T]:
    """Collects items produced elsewhere (a consumer, a publisher stub) and waits for them.

    Equivalent of the .NET `Hypothesist` observers: hand `observer.observe` to the code
    under observation, then `await observer.wait_for(...)` in the test.
    """

    def __init__(self) -> None:
        self._items: list[T] = []

    @property
    def items(self) -> list[T]:
        return list(self._items)

    def observe(self, item: T) -> None:
        self._items.append(item)

    async def observe_async(self, item: T) -> None:
        self.observe(item)

    def clear(self) -> None:
        self._items.clear()

    async def wait_for(
        self,
        predicate: Callable[[T], bool] = lambda _: True,
        *,
        count: int = 1,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,  # noqa: ASYNC109
    ) -> list[T]:
        """Waits until `count` observed items satisfy `predicate`; returns those items."""

        def matches() -> list[T] | None:
            found = [item for item in self._items if predicate(item)]
            return found if len(found) >= count else None

        result: list[T] | None = await wait_until(
            matches, timeout=timeout, message=f"{count} matching item(s)"
        )
        return result or []

    async def assert_none(
        self, predicate: Callable[[T], bool] = lambda _: True, *, within: float = 0.5
    ) -> None:
        """Asserts that nothing matching `predicate` shows up during `within` seconds."""
        await asyncio.sleep(within)
        found: list[Any] = [item for item in self._items if predicate(item)]
        if found:
            message = f"Expected no matching items, observed {found!r}"
            raise AssertionError(message)
