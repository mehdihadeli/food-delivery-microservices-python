"""Argument guards that raise `BadRequestException` so failures map to HTTP 400."""

from collections.abc import Sized
from decimal import Decimal
from uuid import UUID

from platform_core.exceptions import BadRequestException


def against_none[T](value: T | None, name: str) -> T:
    if value is None:
        message = f"'{name}' must not be None."
        raise BadRequestException(message)
    return value


def against_blank(value: str | None, name: str) -> str:
    """Rejects None, empty and whitespace-only strings."""
    if value is None or not value.strip():
        message = f"'{name}' must not be empty or whitespace."
        raise BadRequestException(message)
    return value


def against_empty[S: Sized](value: S | None, name: str) -> S:
    if value is None or len(value) == 0:
        message = f"'{name}' must not be empty."
        raise BadRequestException(message)
    return value


def against_empty_uuid(value: UUID, name: str) -> UUID:
    if value.int == 0:
        message = f"'{name}' must not be the empty UUID."
        raise BadRequestException(message)
    return value


def against_negative[N: (int, float, Decimal)](value: N, name: str) -> N:
    if value < 0:
        message = f"'{name}' must not be negative."
        raise BadRequestException(message)
    return value


def against_negative_or_zero[N: (int, float, Decimal)](value: N, name: str) -> N:
    if value <= 0:
        message = f"'{name}' must be greater than zero."
        raise BadRequestException(message)
    return value


def against_out_of_range[N: (int, float, Decimal)](
    value: N, name: str, *, minimum: N, maximum: N
) -> N:
    if not minimum <= value <= maximum:
        message = f"'{name}' must be between {minimum} and {maximum}."
        raise BadRequestException(message)
    return value
