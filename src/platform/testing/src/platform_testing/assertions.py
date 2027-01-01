"""Assertions: structural comparison and fluent HTTP response checks.

Plain `assert` (rewritten by pytest) is the primary assertion; this module adds what
FluentAssertions' `BeEquivalentTo` and the HTTP extensions give in .NET. For flexible
leaf matching use the `dirty_equals` matchers re-exported from the package root.
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Any, Self

import httpx
from pydantic import BaseModel, TypeAdapter


def to_plain(value: object) -> object:
    """Converts dataclasses, pydantic models, mappings and sequences to plain containers."""
    if isinstance(value, BaseModel):
        return {name: to_plain(item) for name, item in value}
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: to_plain(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        return {key: to_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [to_plain(item) for item in value]
    return value


def equivalence_differences(
    actual: object,
    expected: object,
    *,
    ignore: Iterable[str] = (),
    datetime_tolerance: timedelta = timedelta(seconds=1),
    ignore_order: bool = False,
) -> list[str]:
    """Lists the differences between two structurally compared values (empty when equivalent).

    Args:
        actual: The value under test.
        expected: The expectation; may contain `dirty_equals` matchers.
        ignore: Member names to skip at any depth (for example generated ids).
        datetime_tolerance: Allowed difference between two datetimes.
        ignore_order: Compare sequences without regard to order.
    """
    comparer = _Comparer(
        ignore=frozenset(ignore), tolerance=datetime_tolerance, ignore_order=ignore_order
    )
    return comparer.differences(to_plain(actual), to_plain(expected), "$")


def assert_equivalent(
    actual: object,
    expected: object,
    *,
    ignore: Iterable[str] = (),
    datetime_tolerance: timedelta = timedelta(seconds=1),
    ignore_order: bool = False,
) -> None:
    """Asserts structural equivalence; the failure message lists every difference."""
    differences = equivalence_differences(
        actual,
        expected,
        ignore=ignore,
        datetime_tolerance=datetime_tolerance,
        ignore_order=ignore_order,
    )
    if differences:
        message = "Values are not equivalent:\n" + "\n".join(f"  {item}" for item in differences)
        raise AssertionError(message)


@dataclass(frozen=True, slots=True)
class _Comparer:
    """Walks two plain structures and reports where they differ."""

    ignore: frozenset[str]
    tolerance: timedelta
    ignore_order: bool

    def differences(self, actual: object, expected: object, path: str) -> list[str]:
        if isinstance(actual, dict) and isinstance(expected, dict):
            return self._mappings(actual, expected, path)
        if isinstance(actual, list) and isinstance(expected, list):
            return self._sequences(actual, expected, path)
        if isinstance(actual, datetime) and isinstance(expected, datetime):
            return self._datetimes(actual, expected, path)
        if isinstance(actual, float) and isinstance(expected, float):
            same = math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9)
        else:
            same = bool(expected == actual)
        return [] if same else [f"{path}: {actual!r} != {expected!r}"]

    def _mappings(self, actual: dict[Any, Any], expected: dict[Any, Any], path: str) -> list[str]:
        found: list[str] = []
        for key in actual.keys() | expected.keys():
            if key in self.ignore:
                continue
            if key not in actual:
                found.append(f"{path}.{key}: missing (expected {expected[key]!r})")
            elif key not in expected:
                found.append(f"{path}.{key}: unexpected (got {actual[key]!r})")
            else:
                found.extend(self.differences(actual[key], expected[key], f"{path}.{key}"))
        return found

    def _sequences(self, actual: list[Any], expected: list[Any], path: str) -> list[str]:
        if len(actual) != len(expected):
            return [f"{path}: length {len(actual)} != {len(expected)}"]
        if not self.ignore_order:
            found: list[str] = []
            for index, (a, e) in enumerate(zip(actual, expected, strict=True)):
                found.extend(self.differences(a, e, f"{path}[{index}]"))
            return found
        remaining = list(actual)
        unmatched: list[str] = []
        for index, e in enumerate(expected):
            match = next((a for a in remaining if not self.differences(a, e, path)), None)
            if match is None:
                unmatched.append(f"{path}[{index}]: no element equivalent to {e!r}")
            else:
                remaining.remove(match)
        return unmatched

    def _datetimes(self, actual: datetime, expected: datetime, path: str) -> list[str]:
        if (actual.tzinfo is None) != (expected.tzinfo is None):
            return [f"{path}: {actual!r} and {expected!r} differ in timezone awareness"]
        if abs(actual - expected) > self.tolerance:
            return [f"{path}: {actual!r} is not within {self.tolerance} of {expected!r}"]
        return []


def assert_response(response: httpx.Response) -> "HttpResponseAssertions":
    """Entry point of the fluent response assertions."""
    return HttpResponseAssertions(response)


class HttpResponseAssertions:
    """Fluent checks on an `httpx.Response`; every failure includes the response body."""

    def __init__(self, response: httpx.Response) -> None:
        self._response = response

    @property
    def response(self) -> httpx.Response:
        return self._response

    def has_status(self, status: int | HTTPStatus) -> Self:
        self._require(
            self._response.status_code == int(status),
            f"expected status {int(status)}, got {self._response.status_code}",
        )
        return self

    def is_success(self) -> Self:
        self._require(
            self._response.is_success, f"expected a 2xx status, got {self._response.status_code}"
        )
        return self

    def is_client_error(self) -> Self:
        self._require(
            self._response.is_client_error,
            f"expected a 4xx status, got {self._response.status_code}",
        )
        return self

    def is_server_error(self) -> Self:
        self._require(
            self._response.is_server_error,
            f"expected a 5xx status, got {self._response.status_code}",
        )
        return self

    def has_header(self, name: str, expected: str | None = None) -> Self:
        actual = self._response.headers.get(name)
        self._require(actual is not None, f"expected header {name!r} to be present")
        if expected is not None:
            self._require(
                actual == expected, f"expected header {name!r}={expected!r}, got {actual!r}"
            )
        return self

    def has_content_type(self, media_type: str) -> Self:
        actual = self._response.headers.get("content-type", "")
        self._require(
            actual.split(";", 1)[0].strip().lower() == media_type.lower(),
            f"expected content type {media_type!r}, got {actual!r}",
        )
        return self

    def has_json(self, expected: object, **options: Any) -> Self:  # noqa: ANN401
        """Asserts the JSON body is equivalent to `expected` (see `assert_equivalent`)."""
        differences = equivalence_differences(self.json(), expected, **options)
        self._require(not differences, "JSON body differs:\n" + "\n".join(differences))
        return self

    def has_problem_details(
        self, status: int | HTTPStatus, *, title: str | None = None, detail: str | None = None
    ) -> Self:
        """Asserts an RFC 9457 problem-details body with the given status (and title/detail)."""
        self.has_status(status)
        body = self.json()
        self._require(isinstance(body, dict), "expected a problem-details JSON object")
        problem: dict[str, Any] = body
        self._require(problem.get("status") == int(status), "problem 'status' member mismatch")
        if title is not None:
            self._require(problem.get("title") == title, f"expected title {title!r}")
        if detail is not None:
            self._require(problem.get("detail") == detail, f"expected detail {detail!r}")
        return self

    def json(self) -> Any:  # noqa: ANN401 - JSON is untyped
        return self._response.json()

    def json_as[T](self, model_type: type[T]) -> T:
        """Parses the body into `model_type` (pydantic model, dataclass or typed container)."""
        return TypeAdapter(model_type).validate_python(self._response.json())

    def _require(self, condition: bool, message: str) -> None:  # noqa: FBT001
        if not condition:
            request = self._response.request
            text = f"{request.method} {request.url}: {message}\nBody: {self._response.text[:2000]}"
            raise AssertionError(text)


__all__ = [
    "HttpResponseAssertions",
    "assert_equivalent",
    "assert_response",
    "equivalence_differences",
    "to_plain",
]
