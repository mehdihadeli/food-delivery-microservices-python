"""Wraps a simulated payment provider in ResiliencePipeline.

The provider fails twice with a transient error, then succeeds, so the retry policy recovers.
A second provider always fails, so the circuit opens after repeated failures. No network is used.
"""

from collections.abc import Awaitable, Callable
from logging import getLogger

from platform_resiliency import (
    CircuitOpenException,
    PolicyOptions,
    ResiliencePipeline,
    RetryPolicyOptions,
)

logger = getLogger(__name__)


async def _no_sleep(_seconds: float) -> None:
    """Skips backoff delays so the demo finishes immediately."""


def _flaky_provider(failures_before_success: int) -> Callable[[], Awaitable[str]]:
    remaining = failures_before_success

    async def charge() -> str:
        nonlocal remaining
        if remaining > 0:
            remaining -= 1
            message = "payment provider timed out"
            raise ConnectionError(message)
        return "charge-approved"

    return charge


async def run_demo() -> None:
    options = PolicyOptions(retry=RetryPolicyOptions(count=3, initial_delay_seconds=0.01))
    pipeline = ResiliencePipeline(options, sleep=_no_sleep)

    result = await pipeline.execute(_flaky_provider(failures_before_success=2), circuit="payments")
    print(f"flaky provider: {result}")  # noqa: T201

    always_down = _flaky_provider(failures_before_success=100)
    for attempt in range(1, 6):
        try:
            await pipeline.execute(always_down, circuit="fraud-check")
        except CircuitOpenException as error:
            print(f"call {attempt}: circuit open for {error}")  # noqa: T201
        except ConnectionError as error:
            print(f"call {attempt}: failed after retries ({error})")  # noqa: T201
    logger.info("Resiliency demo finished")
