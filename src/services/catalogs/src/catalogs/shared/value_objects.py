"""Base value objects: positive ids and non-blank text."""

from dataclasses import dataclass

from catalogs.shared.exceptions import InvalidValueException
from platform_core.domain.value_objects import ValueObject


def require_positive(value: int, name: str) -> int:
    """Returns `value` when it is greater than zero."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        message = f"'{name}' must be a whole number greater than zero."
        raise InvalidValueException(message)
    return value


def require_non_negative(value: int, name: str) -> int:
    """Returns `value` when it is zero or more."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        message = f"'{name}' must be a whole number of zero or more."
        raise InvalidValueException(message)
    return value


def require_text(value: str | None, name: str) -> str:
    """Returns `value` when it is neither None, empty nor whitespace."""
    if value is None or not value.strip():
        message = f"'{name}' must not be empty or whitespace."
        raise InvalidValueException(message)
    return value


@dataclass(frozen=True, slots=True)
class PositiveId(ValueObject):
    """A 64-bit identifier greater than zero. Subclass per aggregate so ids do not mix."""

    value: int

    def __post_init__(self) -> None:
        require_positive(self.value, type(self).__name__)

    def __int__(self) -> int:
        return self.value

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True)
class NonBlankText(ValueObject):
    """Text that is neither None, empty nor whitespace. Subclass per meaning."""

    value: str

    def __post_init__(self) -> None:
        require_text(self.value, type(self).__name__)

    def __str__(self) -> str:
        return self.value
