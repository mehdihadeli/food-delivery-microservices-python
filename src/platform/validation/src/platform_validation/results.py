"""Validation outcome types."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from platform_core.exceptions import ValidationException


@dataclass(frozen=True, slots=True)
class ValidationFailure:
    """One failed rule: the offending field and a human readable message."""

    field: str
    message: str

    def __str__(self) -> str:
        return f"{self.field}: {self.message}" if self.field else self.message


@dataclass(frozen=True, slots=True)
class ValidationResult:
    failures: tuple[ValidationFailure, ...] = field(default_factory=tuple)

    @property
    def is_valid(self) -> bool:
        return not self.failures

    @classmethod
    def combine(cls, results: Sequence["ValidationResult"]) -> "ValidationResult":
        return cls(tuple(failure for result in results for failure in result.failures))


class RequestValidationException(ValidationException):
    """Validation failed for a request; keeps the structured failures next to the messages."""

    def __init__(self, request_type: type, failures: Sequence[ValidationFailure]) -> None:
        self.failures: tuple[ValidationFailure, ...] = tuple(failures)
        super().__init__(
            f"Validation failed for type {request_type.__name__}",
            errors=[str(failure) for failure in self.failures],
        )
