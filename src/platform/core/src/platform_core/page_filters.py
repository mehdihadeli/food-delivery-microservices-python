"""Parses the Sieve-style filter and sort expressions carried by a `PageRequest`.

The output is backend-neutral (`Criteria` and `Sort` from `platform_abstractions`), so every
persistence package translates the same parsed tree into its native query.

Filter grammar: comma separated terms of `field<operator>value`. A literal comma inside a value
is written `\\,`. Several values separated by `|` mean "any of". Operators:

| Operator | Meaning | Negated form |
| --- | --- | --- |
| `==` | equals | `!=` |
| `>` `>=` `<` `<=` | comparison | |
| `@=` | contains | `!@=` |
| `_=` | starts with | `!_=` |
| `_-=` | ends with | `!_-=` |

Sort grammar: comma separated field names, a leading `-` meaning descending.
"""

import re
from collections.abc import Collection
from typing import NamedTuple

from platform_abstractions.specification import (
    And,
    Comparison,
    Criteria,
    Field,
    Operator,
    Or,
    Sort,
)
from platform_core.exceptions import BadRequestException

_FIELD_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_TERM_SPLIT = re.compile(r"(?<!\\),")
_VALUE_SPLIT = re.compile(r"(?<!\\)\|")


class _OperatorSpec(NamedTuple):
    token: str
    operator: Operator
    negated: bool


# Longest tokens first so `>=` is not read as `>` and `!_-=` is not read as `!=`.
_OPERATORS: tuple[_OperatorSpec, ...] = (
    _OperatorSpec("!_-=", Operator.ENDS_WITH, negated=True),
    _OperatorSpec("!@=", Operator.CONTAINS, negated=True),
    _OperatorSpec("!_=", Operator.STARTS_WITH, negated=True),
    _OperatorSpec("_-=", Operator.ENDS_WITH, negated=False),
    _OperatorSpec("==", Operator.EQ, negated=False),
    _OperatorSpec("!=", Operator.NE, negated=False),
    _OperatorSpec(">=", Operator.GE, negated=False),
    _OperatorSpec("<=", Operator.LE, negated=False),
    _OperatorSpec("@=", Operator.CONTAINS, negated=False),
    _OperatorSpec("_=", Operator.STARTS_WITH, negated=False),
    _OperatorSpec(">", Operator.GT, negated=False),
    _OperatorSpec("<", Operator.LT, negated=False),
)


def _check_field(name: str, allowed: Collection[str] | None) -> str:
    if not _FIELD_NAME.match(name):
        message = f"'{name}' is not a valid field name."
        raise BadRequestException(message)
    if allowed is not None and name not in allowed:
        message = f"Filtering or sorting by '{name}' is not allowed."
        raise BadRequestException(message)
    return name


def _unescape(value: str) -> str:
    return value.replace("\\,", ",").replace("\\|", "|")


def _split_term(term: str) -> tuple[str, _OperatorSpec, str]:
    best: tuple[int, _OperatorSpec] | None = None
    for spec in _OPERATORS:
        index = term.find(spec.token)
        if index > 0 and (best is None or index < best[0]):
            best = (index, spec)
    if best is None:
        message = f"Filter '{term}' must look like 'field<operator>value'."
        raise BadRequestException(message)
    index, spec = best
    return term[:index].strip(), spec, term[index + len(spec.token) :]


def _term_criteria(name: str, spec: _OperatorSpec, raw_value: str) -> Criteria:
    values = [_unescape(part) for part in _VALUE_SPLIT.split(raw_value)]
    field = Field(name)
    if spec.operator is Operator.EQ:
        return field.eq(values[0]) if len(values) == 1 else field.is_in(tuple(values))
    if spec.operator is Operator.NE:
        return field.ne(values[0]) if len(values) == 1 else field.not_in(tuple(values))
    comparisons = [Comparison(name, spec.operator, value) for value in values]
    if spec.negated:
        # "not contains a|b" means it contains neither.
        negated = [~comparison for comparison in comparisons]
        return negated[0] if len(negated) == 1 else And(operands=tuple(negated))
    return comparisons[0] if len(comparisons) == 1 else Or(operands=tuple(comparisons))


def parse_filters(
    expression: str | None, *, allowed_fields: Collection[str] | None = None
) -> Criteria | None:
    """Parses `price>=10,name@=tea` into one AND-combined criteria tree.

    Values stay strings; the persistence package coerces them to the column type.

    Args:
        expression: The raw `PageRequest.filters` text.
        allowed_fields: When given, any other field name is rejected.

    Raises:
        BadRequestException: When a term is malformed or names a field that is not allowed.
    """
    if not expression or not expression.strip():
        return None
    parts: list[Criteria] = []
    for term in _TERM_SPLIT.split(expression):
        if not term.strip():
            continue
        name, spec, raw_value = _split_term(term)
        _check_field(name, allowed_fields)
        parts.append(_term_criteria(name, spec, raw_value))
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else And(operands=tuple(parts))


def parse_sorts(
    expression: str | None, *, allowed_fields: Collection[str] | None = None
) -> tuple[Sort, ...]:
    """Parses `-price,name` into ordered `Sort` entries.

    Raises:
        BadRequestException: When a name is malformed or not allowed.
    """
    if not expression or not expression.strip():
        return ()
    sorts: list[Sort] = []
    for part in expression.split(","):
        token = part.strip()
        if not token:
            continue
        descending = token.startswith("-")
        name = _check_field(token.removeprefix("-").removeprefix("+"), allowed_fields)
        sorts.append(Sort(field=name, descending=descending))
    return tuple(sorts)
