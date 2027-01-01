"""Retry of transient database failures, the counterpart of EF Core's execution strategy."""

from collections.abc import Awaitable, Callable
from logging import getLogger

from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

logger = getLogger(__name__)

_TRANSIENT_SQLSTATE_CLASSES = ("08",)
_TRANSIENT_SQLSTATES = frozenset(
    {
        "40001",  # serialization_failure
        "40P01",  # deadlock_detected
        "53300",  # too_many_connections
        "57P01",  # admin_shutdown
        "57P02",  # crash_shutdown
        "57P03",  # cannot_connect_now
    }
)


def _sqlstate(exception: DBAPIError) -> str | None:
    original = exception.orig
    for candidate in (original, getattr(original, "__cause__", None)):
        state = getattr(candidate, "sqlstate", None) or getattr(candidate, "pgcode", None)
        if isinstance(state, str):
            return state
    return None


def is_transient_error(exception: BaseException) -> bool:
    """True for failures that may succeed when the whole operation is run again.

    Covers lost or refused connections, serialization failures, deadlocks and server
    shutdowns. Constraint violations and bad SQL are never transient.
    """
    if isinstance(exception, DBAPIError):
        if exception.connection_invalidated:
            return True
        state = _sqlstate(exception)
        if state is not None:
            return state in _TRANSIENT_SQLSTATES or state.startswith(_TRANSIENT_SQLSTATE_CLASSES)
        return isinstance(exception, OperationalError | InterfaceError)
    return isinstance(exception, ConnectionError | TimeoutError)


def _log_retry(state: RetryCallState) -> None:
    outcome = state.outcome
    logger.warning(
        "Transient database failure on attempt %d, retrying: %s",
        state.attempt_number,
        outcome.exception() if outcome is not None else "unknown",
    )


async def retry_on_transient[T](
    operation: Callable[[], Awaitable[T]],
    *,
    attempts: int = 5,
    max_delay_seconds: float = 10,
) -> T:
    """Runs `operation`, repeating it with jittered exponential backoff on transient errors.

    The operation must be safe to repeat in full, so wrap whole transactions, not single
    statements inside one.

    Raises:
        Exception: The last error once `attempts` is exhausted, or any non-transient error at once.
    """
    retrying = AsyncRetrying(
        stop=stop_after_attempt(attempts),
        wait=wait_exponential_jitter(multiplier=0.1, max=max_delay_seconds),
        retry=retry_if_exception(is_transient_error),
        before_sleep=_log_retry,
        reraise=True,
    )
    return await retrying(operation)
