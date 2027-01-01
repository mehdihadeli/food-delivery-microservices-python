import asyncio

import pytest

from platform_testing.workers import WorkerRunner


async def should_cancel_running_workers_when_block_exits() -> None:
    cancelled = asyncio.Event()

    async def forever() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    async with WorkerRunner() as workers:
        workers.start("forever", forever)
        await asyncio.sleep(0)

    assert cancelled.is_set()


async def should_reraise_worker_failure_when_block_succeeds() -> None:
    async def broken() -> None:
        message = "consumer crashed"
        raise RuntimeError(message)

    async def run_block() -> None:
        async with WorkerRunner() as workers:
            workers.start("broken", broken)
            await asyncio.sleep(0.01)

    with pytest.raises(RuntimeError, match="consumer crashed"):
        await run_block()


async def should_not_mask_block_error_when_worker_also_fails() -> None:
    async def broken() -> None:
        message = "worker failed"
        raise RuntimeError(message)

    async def run_block() -> None:
        async with WorkerRunner() as workers:
            workers.start("broken", broken)
            await asyncio.sleep(0.01)
            block_error = KeyError("block failed")
            raise block_error

    with pytest.raises(KeyError):
        await run_block()


async def should_report_failure_through_raise_if_failed_when_worker_crashed() -> None:
    async def broken() -> None:
        message = "relay down"
        raise ValueError(message)

    async def run_block() -> None:
        async with WorkerRunner() as workers:
            workers.start("relay", broken)
            await asyncio.sleep(0.01)
            workers.raise_if_failed()

    with pytest.raises(ValueError, match="relay down"):
        await run_block()


async def should_reject_duplicate_worker_names_when_started_twice() -> None:
    async def idle() -> None:
        await asyncio.Event().wait()

    async with WorkerRunner() as workers:
        workers.start("idle", idle)
        with pytest.raises(ValueError, match="already started"):
            workers.start("idle", idle)
