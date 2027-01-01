"""Runs background workers (consumers, outbox relays) as tasks for the duration of one test."""

import asyncio
from collections.abc import Callable, Coroutine
from types import TracebackType
from typing import Any, Self


class WorkerRunner:
    """Starts workers as asyncio tasks and cancels them when the block exits.

    A worker that fails is reported by `raise_if_failed` and, if the block itself succeeded,
    re-raised on exit so a broken consumer cannot pass a test silently.

    ```python
    async with WorkerRunner() as workers:
        workers.start("orders", lambda: consumer.run_forever())
        await wait_until(lambda: len(received) == 1)
    ```
    """

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def start(self, name: str, worker: Callable[[], Coroutine[Any, Any, None]]) -> None:
        """Starts `worker` as a task named `name`.

        Raises:
            ValueError: When a worker with the same name is already running.
        """
        if name in self._tasks:
            message = f"A worker named {name!r} is already started."
            raise ValueError(message)
        self._tasks[name] = asyncio.create_task(worker(), name=name)

    def raise_if_failed(self) -> None:
        """Re-raises the first worker exception, if any worker has failed."""
        for task in self._tasks.values():
            if task.done() and not task.cancelled():
                error = task.exception()
                if error is not None:
                    raise error

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        for task in self._tasks.values():
            task.cancel()
        results = await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        failures = [
            result
            for result in results
            if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError)
        ]
        if failures and exc_type is None:
            raise failures[0]
