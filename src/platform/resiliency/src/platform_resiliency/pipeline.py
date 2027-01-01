"""Resilience pipeline: timeout > retry > circuit breaker > bulkhead > operation.

The layering follows the .NET building block (Polly): retry is the outermost per-attempt policy,
the circuit breaker short-circuits attempts, the bulkhead bounds concurrency, and a total timeout
wraps everything. Retries use tenacity, circuit breaking uses purgatory.
"""

import asyncio
from collections.abc import Awaitable, Callable
from logging import getLogger

import httpx
from purgatory import AsyncCircuitBreakerFactory
from purgatory.domain.model import OpenedState
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from platform_core.exceptions import CustomException
from platform_resiliency.bulkhead import Bulkhead
from platform_resiliency.errors import (
    BulkheadRejectedException,
    CircuitOpenException,
    OperationTimeoutException,
)
from platform_resiliency.options import PolicyOptions

logger = getLogger(__name__)

NOT_FOUND = 404
TransientPredicate = Callable[[BaseException], bool]


def is_transient(exc: BaseException) -> bool:
    """Whether a failure is worth retrying and counting towards the circuit breaker.

    Network errors, OS-level errors and timeouts are transient. Domain errors raised by this
    codebase (``CustomException``) are not, except 5xx-status ones; HTTP 404 is never transient.
    """
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status != NOT_FOUND and (status >= 500 or status in {408, 429})  # noqa: PLR2004
    if isinstance(exc, (BulkheadRejectedException, CircuitOpenException)):
        return False
    if isinstance(exc, CustomException):
        return exc.status_code >= 500  # noqa: PLR2004
    return isinstance(exc, (httpx.TransportError, OSError, TimeoutError))


class ResiliencePipeline:
    """Runs awaitable operations under the configured policies.

    Circuit breakers and bulkheads are kept per ``circuit`` name, so one failing dependency does
    not block calls to another. Create one pipeline per process and share it.
    """

    def __init__(
        self,
        options: PolicyOptions | None = None,
        *,
        transient: TransientPredicate = is_transient,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._options = options or PolicyOptions()
        self._transient = transient
        self._sleep = sleep
        breaker = self._options.circuit_breaker
        self._breakers = AsyncCircuitBreakerFactory(
            default_threshold=breaker.exceptions_allowed_before_breaking,
            default_ttl=breaker.duration_of_break,
        )
        self._bulkheads: dict[str, Bulkhead] = {}

    async def execute[T](
        self, operation: Callable[[], Awaitable[T]], *, circuit: str = "default"
    ) -> T:
        """Run ``operation`` and return its result, or raise the final failure."""
        timeout_seconds = self._options.timeout.timeout_in_seconds
        scope = asyncio.timeout(timeout_seconds)
        try:
            async with scope:
                return await self._with_retry(operation, circuit)
        except TimeoutError as exc:
            if scope.expired():
                raise OperationTimeoutException(timeout_seconds) from exc
            raise

    async def _with_retry[T](self, operation: Callable[[], Awaitable[T]], circuit: str) -> T:
        retry = self._options.retry
        retrying = AsyncRetrying(
            stop=stop_after_attempt(retry.count + 1),
            wait=wait_exponential_jitter(
                initial=retry.initial_delay_seconds,
                max=retry.maximum_delay_seconds,
                exp_base=retry.backoff_power,
                jitter=retry.jitter_seconds,
            ),
            retry=retry_if_exception(self._transient),
            before_sleep=self._log_retry,
            sleep=self._sleep,
            reraise=True,
        )
        return await retrying(self._attempt, operation, circuit)

    async def _attempt[T](self, operation: Callable[[], Awaitable[T]], circuit: str) -> T:
        breaker = await self._breakers.get_breaker(
            circuit, exclude=[(BaseException, self._is_not_transient)]
        )
        try:
            async with breaker, self._bulkhead(circuit):
                return await operation()
        except OpenedState as exc:
            raise CircuitOpenException(circuit) from exc

    def _bulkhead(self, circuit: str) -> Bulkhead:
        bulkhead = self._bulkheads.get(circuit)
        if bulkhead is None:
            options = self._options.bulkhead
            bulkhead = Bulkhead(
                name=circuit,
                max_parallelization=options.max_parallelization,
                max_queuing_actions=options.max_queuing_actions,
            )
            self._bulkheads[circuit] = bulkhead
        return bulkhead

    def _is_not_transient(self, exc: BaseException) -> bool:
        return not self._transient(exc)

    @staticmethod
    def _log_retry(state: RetryCallState) -> None:
        outcome = state.outcome
        error = outcome.exception() if outcome is not None else None
        logger.warning(
            "Attempt %d failed (%s); retrying",
            state.attempt_number,
            type(error).__name__ if error is not None else "unknown",
        )
