import asyncio

import httpx
import pytest

from platform_resiliency import (
    BulkheadPolicyOptions,
    BulkheadRejectedException,
    CircuitBreakerPolicyOptions,
    CircuitOpenException,
    OperationTimeoutException,
    PolicyOptions,
    ResiliencePipeline,
    RetryPolicyOptions,
    TimeoutPolicyOptions,
)


class Flaky:
    """Fails with ``error`` for the first ``failures`` calls, then returns ``"ok"``."""

    def __init__(self, failures: int, error: Exception | None = None) -> None:
        self.failures = failures
        self.error = error or ConnectionError("down")
        self.calls = 0

    async def __call__(self) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return "ok"


def fast_options(
    *,
    retries: int = 0,
    threshold: int = 100,
    break_seconds: float = 30,
    timeout: float = 5,
    parallel: int = 10,
    queue: int = 5,
) -> PolicyOptions:
    return PolicyOptions(
        retry=RetryPolicyOptions(
            count=retries, initial_delay_seconds=0, maximum_delay_seconds=0, jitter_seconds=0
        ),
        circuit_breaker=CircuitBreakerPolicyOptions(
            duration_of_break=break_seconds, exceptions_allowed_before_breaking=threshold
        ),
        bulkhead=BulkheadPolicyOptions(max_parallelization=parallel, max_queuing_actions=queue),
        timeout=TimeoutPolicyOptions(timeout_in_seconds=timeout),
    )


async def should_return_result_when_operation_succeeds(pipeline: ResiliencePipeline) -> None:
    operation = Flaky(failures=0)

    assert await pipeline.execute(operation) == "ok"
    assert operation.calls == 1


async def should_retry_until_success_when_failures_are_transient(
    pipeline: ResiliencePipeline,
) -> None:
    operation = Flaky(failures=2)

    assert await pipeline.execute(operation) == "ok"
    assert operation.calls == 3


async def should_raise_last_error_when_retries_are_exhausted(
    pipeline: ResiliencePipeline,
) -> None:
    operation = Flaky(failures=99)

    with pytest.raises(ConnectionError):
        await pipeline.execute(operation)

    assert operation.calls == 4  # first attempt + 3 retries


async def should_not_retry_when_error_is_not_transient(pipeline: ResiliencePipeline) -> None:
    operation = Flaky(failures=99, error=ValueError("bad input"))

    with pytest.raises(ValueError, match="bad input"):
        await pipeline.execute(operation)

    assert operation.calls == 1


async def should_not_retry_when_response_is_not_found(pipeline: ResiliencePipeline) -> None:
    request = httpx.Request("GET", "http://svc/x")
    error = httpx.HTTPStatusError(
        "missing", request=request, response=httpx.Response(404, request=request)
    )
    operation = Flaky(failures=99, error=error)

    with pytest.raises(httpx.HTTPStatusError):
        await pipeline.execute(operation)

    assert operation.calls == 1


async def should_retry_when_status_is_server_error(pipeline: ResiliencePipeline) -> None:
    request = httpx.Request("GET", "http://svc/x")
    error = httpx.HTTPStatusError(
        "boom", request=request, response=httpx.Response(503, request=request)
    )
    operation = Flaky(failures=1, error=error)

    assert await pipeline.execute(operation) == "ok"
    assert operation.calls == 2


async def should_reject_calls_when_circuit_is_open() -> None:
    pipeline = ResiliencePipeline(fast_options(threshold=2))
    operation = Flaky(failures=99)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            await pipeline.execute(operation)

    with pytest.raises(CircuitOpenException):
        await pipeline.execute(operation)

    assert operation.calls == 2


async def should_keep_circuits_independent_when_names_differ() -> None:
    pipeline = ResiliencePipeline(fast_options(threshold=1))
    with pytest.raises(ConnectionError):
        await pipeline.execute(Flaky(failures=99), circuit="a")

    assert await pipeline.execute(Flaky(failures=0), circuit="b") == "ok"
    with pytest.raises(CircuitOpenException):
        await pipeline.execute(Flaky(failures=0), circuit="a")


async def should_close_circuit_when_trial_call_succeeds_after_break() -> None:
    pipeline = ResiliencePipeline(fast_options(threshold=1, break_seconds=0.1))
    with pytest.raises(ConnectionError):
        await pipeline.execute(Flaky(failures=99))
    with pytest.raises(CircuitOpenException):
        await pipeline.execute(Flaky(failures=0))

    await asyncio.sleep(0.15)

    assert await pipeline.execute(Flaky(failures=0)) == "ok"
    assert await pipeline.execute(Flaky(failures=0)) == "ok"


async def should_not_count_non_transient_errors_when_circuit_counts_failures() -> None:
    pipeline = ResiliencePipeline(fast_options(threshold=1))
    for _ in range(3):
        with pytest.raises(ValueError, match="bad"):
            await pipeline.execute(Flaky(failures=99, error=ValueError("bad")))

    assert await pipeline.execute(Flaky(failures=0)) == "ok"


async def should_raise_timeout_when_operation_takes_too_long() -> None:
    pipeline = ResiliencePipeline(fast_options(timeout=0.05))

    async def slow() -> str:
        await asyncio.sleep(1)
        return "late"

    with pytest.raises(OperationTimeoutException) as caught:
        await pipeline.execute(slow)

    assert caught.value.status_code == 504


async def should_reject_when_bulkhead_and_queue_are_full() -> None:
    pipeline = ResiliencePipeline(fast_options(parallel=1, queue=0))
    release = asyncio.Event()
    started = asyncio.Event()

    async def blocking() -> str:
        started.set()
        await release.wait()
        return "done"

    first = asyncio.create_task(pipeline.execute(blocking))
    await started.wait()

    with pytest.raises(BulkheadRejectedException):
        await pipeline.execute(Flaky(failures=0))

    release.set()
    assert await first == "done"


async def should_queue_call_when_bulkhead_is_busy_but_queue_has_room() -> None:
    pipeline = ResiliencePipeline(fast_options(parallel=1, queue=1))
    release = asyncio.Event()
    started = asyncio.Event()

    async def blocking() -> str:
        started.set()
        await release.wait()
        return "first"

    first = asyncio.create_task(pipeline.execute(blocking))
    await started.wait()
    second = asyncio.create_task(pipeline.execute(Flaky(failures=0)))
    await asyncio.sleep(0)

    assert not second.done()
    release.set()

    assert await first == "first"
    assert await second == "ok"


def should_bind_policy_options_when_environment_variables_are_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POLICY_RETRY__COUNT", "7")
    monkeypatch.setenv("POLICY_CIRCUIT_BREAKER__DURATION_OF_BREAK", "12")
    monkeypatch.setenv("POLICY_BULKHEAD__MAX_PARALLELIZATION", "3")

    options = PolicyOptions()

    assert options.retry.count == 7
    assert options.circuit_breaker.duration_of_break == 12
    assert options.bulkhead.max_parallelization == 3


def should_use_net_defaults_when_nothing_is_configured() -> None:
    options = PolicyOptions()

    assert options.bulkhead.max_parallelization == 10
    assert options.bulkhead.max_queuing_actions == 5
    assert options.circuit_breaker.duration_of_break == 30
    assert options.circuit_breaker.exceptions_allowed_before_breaking == 4
    assert options.retry.count == 3
    assert options.retry.backoff_power == 2
    assert options.timeout.timeout_in_seconds == 30
