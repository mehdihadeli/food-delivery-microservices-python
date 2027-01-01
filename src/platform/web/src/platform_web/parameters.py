"""Reading typed values from headers and query strings."""

import json
from enum import StrEnum
from logging import getLogger
from typing import Protocol

from pydantic import TypeAdapter, ValidationError

logger = getLogger(__name__)


class ParameterPick(StrEnum):
    FIRST = "first"
    LAST = "last"


class MultiValueSource(Protocol):
    """``starlette.datastructures.Headers`` and ``QueryParams`` both satisfy this."""

    def getlist(self, key: str) -> list[str]: ...


def all_values[T](source: MultiValueSource, key: str, kind: type[T]) -> list[T]:
    """Every value of ``key`` converted to ``kind``; values that do not convert are skipped."""
    adapter = TypeAdapter(kind)
    values: list[T] = []
    for raw in source.getlist(key):
        try:
            values.append(adapter.validate_strings(raw))
        except ValidationError:
            logger.debug("Skipping value %r of %s: not a valid %s", raw, key, kind)
    return values


def get_value[T](
    source: MultiValueSource,
    key: str,
    kind: type[T],
    default: T,
    pick: ParameterPick = ParameterPick.FIRST,
) -> T:
    """The first (or last) convertible value of ``key``, or ``default`` when there is none."""
    values = all_values(source, key, kind)
    if not values:
        return default
    return values[0] if pick is ParameterPick.FIRST else values[-1]


def get_collection[T](
    source: MultiValueSource, key: str, kind: type[T], default: list[T] | None = None
) -> list[T] | None:
    """Values of ``key`` as a list; a JSON object or array value is parsed instead of converted.

    Returns ``default`` when the key is absent, like the .NET ``GetCollection``.
    """
    raw_values = source.getlist(key)
    if not raw_values:
        return default
    adapter = TypeAdapter(kind)
    items: list[T] = []
    for raw in raw_values:
        try:
            if _looks_like_json(raw):
                parsed = json.loads(raw)
                values = parsed if isinstance(parsed, list) else [parsed]
                items.extend(adapter.validate_python(item) for item in values)
            else:
                items.append(adapter.validate_strings(raw))
        except (ValidationError, json.JSONDecodeError):
            logger.debug("Skipping value %r of %s: not convertible", raw, key)
    return items


def _looks_like_json(value: str) -> bool:
    text = value.strip()
    return (text.startswith("{") and text.endswith("}")) or (
        text.startswith("[") and text.endswith("]")
    )
