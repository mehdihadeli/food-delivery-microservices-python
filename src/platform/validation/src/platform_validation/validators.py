"""Validator abstractions and a small fluent rule DSL.

Pydantic already validates *shape* (types, ranges, formats); validators here cover the checks a
request model cannot express alone, including rules that need I/O (for example uniqueness).
"""

# ruff: noqa: ANN401
# Comparison rules intentionally accept any orderable value.
import dataclasses
import inspect
import re
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Sized
from logging import getLogger
from typing import Any, Self

from pydantic import BaseModel, TypeAdapter
from pydantic import ValidationError as PydanticValidationError

from platform_validation.results import ValidationFailure, ValidationResult

logger = getLogger(__name__)

type Predicate[V, R] = Callable[[V, R], bool | Awaitable[bool]]


class Validator[TRequest](ABC):
    """Validates one request type. Register implementations in a `ValidatorRegistry`."""

    @abstractmethod
    async def validate(self, request: TRequest) -> ValidationResult: ...


class PydanticValidator[TRequest](Validator[TRequest]):
    """Re-validates a request instance against its own pydantic/dataclass field constraints.

    Useful when requests are built with ``model_construct`` or mutated after creation.
    """

    def __init__(self, request_type: type[TRequest]) -> None:
        self._request_type = request_type
        self._adapter = TypeAdapter(request_type)

    @staticmethod
    def _raw_fields(request: object) -> object:
        """Unwraps model/dataclass instances so pydantic re-runs field validation on them."""
        if isinstance(request, BaseModel):
            return dict(request)
        if dataclasses.is_dataclass(request) and not isinstance(request, type):
            return {f.name: getattr(request, f.name) for f in dataclasses.fields(request)}
        return request

    async def validate(self, request: TRequest) -> ValidationResult:
        try:
            self._adapter.validate_python(self._raw_fields(request))
        except PydanticValidationError as exc:
            return ValidationResult(
                tuple(
                    ValidationFailure(".".join(str(part) for part in error["loc"]), error["msg"])
                    for error in exc.errors()
                )
            )
        return ValidationResult()


class _Check[V, R]:
    __slots__ = ("message", "predicate")

    def __init__(self, predicate: Predicate[V, R], message: str) -> None:
        self.predicate = predicate
        self.message = message


class RuleBuilder[TRequest, TValue]:
    """Collects checks for one field; every failing check yields its own failure."""

    def __init__(self, field_name: str, selector: Callable[[TRequest], TValue]) -> None:
        self._field = field_name
        self._selector = selector
        self._checks: list[_Check[TValue, TRequest]] = []

    def must(self, predicate: Predicate[TValue, TRequest], message: str | None = None) -> Self:
        """Adds a custom (sync or async) predicate receiving the value and the whole request."""
        self._checks.append(_Check(predicate, message or f"'{self._field}' is not valid."))
        return self

    def _add(self, predicate: Callable[[Any, Any], bool | Awaitable[bool]], message: str) -> Self:
        self._checks.append(_Check(predicate, message))
        return self

    def not_none(self, message: str | None = None) -> Self:
        return self._add(
            lambda value, _: value is not None, message or f"'{self._field}' must not be null."
        )

    def not_empty(self, message: str | None = None) -> Self:
        """Fails for ``None``, blank strings and empty collections (zero and False are valid)."""

        def check(value: TValue, _: TRequest) -> bool:
            if value is None:
                return False
            if isinstance(value, str):
                return bool(value.strip())
            if isinstance(value, Sized):
                return len(value) > 0
            return True

        return self.must(check, message or f"'{self._field}' must not be empty.")

    def min_length(self, minimum: int, message: str | None = None) -> Self:
        return self._add(
            lambda value, _: value is not None and len(value) >= minimum,
            message or f"'{self._field}' must be at least {minimum} characters long.",
        )

    def max_length(self, maximum: int, message: str | None = None) -> Self:
        return self._add(
            lambda value, _: value is None or len(value) <= maximum,
            message or f"'{self._field}' must be at most {maximum} characters long.",
        )

    def greater_than(self, bound: Any, message: str | None = None) -> Self:
        return self._add(
            lambda value, _: value is not None and value > bound,
            message or f"'{self._field}' must be greater than {bound}.",
        )

    def greater_than_or_equal_to(
        self,
        bound: Any,
        message: str | None = None,
    ) -> Self:
        return self._add(
            lambda value, _: value is not None and value >= bound,
            message or f"'{self._field}' must be greater than or equal to {bound}.",
        )

    def less_than(self, bound: Any, message: str | None = None) -> Self:
        return self._add(
            lambda value, _: value is not None and value < bound,
            message or f"'{self._field}' must be less than {bound}.",
        )

    def less_than_or_equal_to(
        self,
        bound: Any,
        message: str | None = None,
    ) -> Self:
        return self._add(
            lambda value, _: value is not None and value <= bound,
            message or f"'{self._field}' must be less than or equal to {bound}.",
        )

    def between(
        self,
        low: Any,
        high: Any,
        message: str | None = None,
    ) -> Self:
        """Inclusive range check."""
        return self._add(
            lambda value, _: value is not None and low <= value <= high,
            message or f"'{self._field}' must be between {low} and {high}.",
        )

    def matches(self, pattern: str, message: str | None = None) -> Self:
        compiled = re.compile(pattern)
        return self._add(
            lambda value, _: isinstance(value, str) and compiled.fullmatch(value) is not None,
            message or f"'{self._field}' is not in the correct format.",
        )

    async def evaluate(self, request: TRequest) -> list[ValidationFailure]:
        value = self._selector(request)
        failures: list[ValidationFailure] = []
        for check in self._checks:
            outcome = check.predicate(value, request)
            passed = await outcome if inspect.isawaitable(outcome) else outcome
            if not passed:
                failures.append(ValidationFailure(self._field, check.message))
        return failures


class RuleValidator[TRequest](Validator[TRequest]):
    """Declarative validator: declare rules in ``__init__`` with ``rule_for``."""

    def __init__(self) -> None:
        self._rules: list[RuleBuilder[TRequest, Any]] = []

    def rule_for[TValue](
        self, field_name: str, selector: Callable[[TRequest], TValue]
    ) -> RuleBuilder[TRequest, TValue]:
        rule: RuleBuilder[TRequest, TValue] = RuleBuilder(field_name, selector)
        self._rules.append(rule)
        return rule

    async def validate(self, request: TRequest) -> ValidationResult:
        failures: list[ValidationFailure] = []
        for rule in self._rules:
            failures.extend(await rule.evaluate(request))
        return ValidationResult(tuple(failures))
