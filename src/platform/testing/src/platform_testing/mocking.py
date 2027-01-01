"""Substitutes (NSubstitute-style) on top of `unittest.mock` auto-specs."""

from typing import Any, cast
from unittest.mock import Mock, call, create_autospec


def substitute_for[T](spec: type[T], **return_values: object) -> T:
    """Creates a strict stand-in for `spec` (class or Protocol); async methods become awaitable.

    Unknown attributes raise `AttributeError` and calls are checked against the real signature,
    so a substitute cannot silently drift from the interface it replaces.

    Args:
        spec: The type to imitate.
        **return_values: Initial `method=value` return values.
    """
    substitute = create_autospec(spec, instance=True, spec_set=True)
    for name, value in return_values.items():
        getattr(substitute, name).return_value = value
    return cast("T", substitute)


def assert_received(method: object, *args: Any, times: int | None = None, **kwargs: Any) -> None:  # noqa: ANN401
    """Asserts a substitute's method was called (optionally with `args`/`kwargs` and `times`)."""
    mock = cast("Mock", method)
    matching = (
        mock.call_count
        if not args and not kwargs
        else sum(1 for item in mock.call_args_list if item == call(*args, **kwargs))
    )
    if times is None:
        if matching == 0:
            message = (
                f"Expected a call to {mock._extract_mock_name()}; calls: {mock.call_args_list}"  # noqa: SLF001
            )
            raise AssertionError(message)
    elif matching != times:
        message = (
            f"Expected {times} call(s) to {mock._extract_mock_name()}, got {matching}; "  # noqa: SLF001
            f"calls: {mock.call_args_list}"
        )
        raise AssertionError(message)


def assert_not_received(method: object) -> None:
    """Asserts a substitute's method was never called."""
    assert_received(method, times=0)
