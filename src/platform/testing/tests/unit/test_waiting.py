import asyncio

import pytest

from platform_testing import Observer, wait_until


async def should_return_value_when_condition_becomes_true() -> None:
    calls = 0

    def condition() -> str | None:
        nonlocal calls
        calls += 1
        return "ready" if calls >= 3 else None

    assert await wait_until(condition, interval=0.001) == "ready"


async def should_support_async_conditions_when_waiting() -> None:
    async def condition() -> int:
        await asyncio.sleep(0)
        return 7

    assert await wait_until(condition) == 7


async def should_raise_timeout_when_condition_never_holds() -> None:
    with pytest.raises(TimeoutError, match="the thing"):
        await wait_until(lambda: False, timeout=0.05, interval=0.01, message="the thing")


async def should_collect_matching_items_when_waiting_on_an_observer() -> None:
    observer: Observer[int] = Observer()

    async def produce() -> None:
        for value in range(5):
            await asyncio.sleep(0.005)
            observer.observe(value)

    task = asyncio.create_task(produce())
    found = await observer.wait_for(lambda value: value % 2 == 0, count=2, timeout=2)
    await task

    assert found[:2] == [0, 2]
    assert observer.items == [0, 1, 2, 3, 4]


async def should_time_out_when_expected_items_never_arrive() -> None:
    observer: Observer[str] = Observer()

    with pytest.raises(TimeoutError):
        await observer.wait_for(timeout=0.05)


async def should_pass_when_nothing_matching_is_observed() -> None:
    observer: Observer[int] = Observer()
    await observer.observe_async(1)

    await observer.assert_none(lambda value: value > 5, within=0.01)


async def should_fail_when_unexpected_item_is_observed() -> None:
    observer: Observer[int] = Observer()
    observer.observe(9)

    with pytest.raises(AssertionError, match="observed"):
        await observer.assert_none(lambda value: value > 5, within=0.01)

    observer.clear()
    assert observer.items == []
