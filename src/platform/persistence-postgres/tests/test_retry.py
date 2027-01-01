import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError

from platform_persistence_postgres.retry import is_transient_error, retry_on_transient


class _DriverError(Exception):
    def __init__(self, sqlstate: str | None = None) -> None:
        super().__init__("driver failure")
        self.sqlstate = sqlstate


def _wrapped(sqlstate: str) -> Exception:
    """A driver error whose SQLSTATE sits on `__cause__`, like asyncpg's adapted errors."""
    error = Exception("adapted")
    error.__cause__ = _DriverError(sqlstate)
    return error


def _operational(original: Exception, *, invalidated: bool = False) -> OperationalError:
    statement = "select 1"
    return OperationalError(statement, None, original, connection_invalidated=invalidated)


@pytest.mark.parametrize("sqlstate", ["40001", "40P01", "53300", "57P01", "08006", "08001"])
def should_treat_as_transient_when_sqlstate_is_retryable(sqlstate: str) -> None:
    assert is_transient_error(_operational(_DriverError(sqlstate)))


def should_find_sqlstate_on_the_cause_when_driver_error_is_adapted() -> None:
    assert is_transient_error(DBAPIError("select 1", None, _wrapped("40001")))
    assert not is_transient_error(DBAPIError("select 1", None, _wrapped("23505")))


def should_treat_as_transient_when_connection_was_invalidated() -> None:
    assert is_transient_error(_operational(Exception("gone"), invalidated=True))


def should_treat_operational_error_without_state_as_transient() -> None:
    assert is_transient_error(_operational(Exception("timeout")))


@pytest.mark.parametrize("sqlstate", ["23505", "42P01", "22001"])
def should_not_treat_as_transient_when_sqlstate_is_a_data_or_syntax_error(sqlstate: str) -> None:
    assert not is_transient_error(_operational(_DriverError(sqlstate)))


def should_not_treat_integrity_error_as_transient() -> None:
    assert not is_transient_error(IntegrityError("insert", None, Exception("duplicate")))


@pytest.mark.parametrize("error", [ConnectionError("reset"), TimeoutError("slow")])
def should_treat_network_errors_as_transient(error: Exception) -> None:
    assert is_transient_error(error)


def should_not_treat_programming_errors_as_transient() -> None:
    assert not is_transient_error(ValueError("bug"))


async def should_return_result_after_transient_failures_when_retrying() -> None:
    calls: list[int] = []

    async def operation() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError
        return "ok"

    result = await retry_on_transient(operation, attempts=5, max_delay_seconds=0.01)

    assert result == "ok"
    assert len(calls) == 3


async def should_raise_last_error_when_attempts_are_exhausted() -> None:
    calls: list[int] = []

    async def operation() -> None:
        calls.append(1)
        raise ConnectionError

    with pytest.raises(ConnectionError):
        await retry_on_transient(operation, attempts=3, max_delay_seconds=0.01)

    assert len(calls) == 3


async def should_fail_immediately_when_error_is_not_transient() -> None:
    calls: list[int] = []

    async def operation() -> None:
        calls.append(1)
        message = "bug"
        raise ValueError(message)

    with pytest.raises(ValueError, match="bug"):
        await retry_on_transient(operation, attempts=5, max_delay_seconds=0.01)

    assert len(calls) == 1
