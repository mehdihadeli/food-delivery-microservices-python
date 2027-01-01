"""Translates backend-neutral specifications into SQLAlchemy statements."""

import operator
from collections.abc import Callable, Iterable
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, inspect, not_, or_
from sqlalchemy.orm import InstrumentedAttribute

from platform_abstractions.specification import (
    And,
    Comparison,
    Criteria,
    Not,
    Operator,
    Or,
    Sort,
    Specification,
)
from platform_core.exceptions import BadRequestException

_COMPARATORS: dict[Operator, Callable[[Any, Any], ColumnElement[bool]]] = {
    Operator.EQ: operator.eq,
    Operator.NE: operator.ne,
    Operator.GT: operator.gt,
    Operator.GE: operator.ge,
    Operator.LT: operator.lt,
    Operator.LE: operator.le,
}
_TRUE = frozenset({"true", "1", "yes"})
_FALSE = frozenset({"false", "0", "no"})


def column_names(entity_type: type) -> frozenset[str]:
    """Names of the mapped columns of `entity_type`; the only fields queries may use."""
    return frozenset(attribute.key for attribute in inspect(entity_type).column_attrs)


def attribute_for(entity_type: type, field: str) -> InstrumentedAttribute[Any]:
    """Returns the mapped column attribute for `field`.

    Raises:
        BadRequestException: When `field` is not a mapped column.
    """
    if field not in column_names(entity_type):
        message = f"Unknown field '{field}'."
        raise BadRequestException(message)
    return getattr(entity_type, field)


def _python_type(attribute: InstrumentedAttribute[Any]) -> type | None:
    try:
        return attribute.type.python_type
    except NotImplementedError:
        return None


def _parse_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ValueError(value)


def _parse_enum(enum_type: type[Enum], value: str) -> Enum:
    try:
        return enum_type(value)
    except ValueError:
        return enum_type[value]


def _convert(python_type: type, value: str) -> object:  # noqa: PLR0911 - one branch per type
    if python_type is bool:
        return _parse_bool(value)
    if python_type is datetime:
        return datetime.fromisoformat(value)
    if python_type is date:
        return date.fromisoformat(value)
    if python_type is UUID:
        return UUID(value)
    if python_type is Decimal:
        try:
            return Decimal(value)
        except InvalidOperation as error:
            raise ValueError(value) from error
    if issubclass(python_type, Enum):
        return _parse_enum(python_type, value)
    return python_type(value)


def coerce_value(attribute: InstrumentedAttribute[Any], value: object) -> object:
    """Converts a textual filter value to the column's Python type.

    Values that already have the right type (for example from a `Field("price").ge(10)`
    specification) pass through unchanged.

    Raises:
        BadRequestException: When the text cannot be converted.
    """
    python_type = _python_type(attribute)
    if value is None or python_type is None or isinstance(value, python_type):
        return value
    if not isinstance(value, str):
        return value
    try:
        return _convert(python_type, value)
    except (ValueError, KeyError) as error:
        message = f"Value '{value}' is not valid for field '{attribute.key}'."
        raise BadRequestException(message, cause=error) from error


def _text_value(attribute: InstrumentedAttribute[Any], value: object) -> str:
    if _python_type(attribute) is not str:
        message = f"Text matching is not supported for field '{attribute.key}'."
        raise BadRequestException(message)
    return str(value)


def _comparison_clause(  # noqa: PLR0911 - one branch per operator family
    entity_type: type, comparison: Comparison
) -> ColumnElement[bool]:
    attribute = attribute_for(entity_type, comparison.field)
    comparison_operator = comparison.operator
    if comparison_operator in (Operator.IN, Operator.NOT_IN):
        values = [
            coerce_value(attribute, item) for item in cast("Iterable[object]", comparison.value)
        ]
        return (
            attribute.in_(values)
            if comparison_operator is Operator.IN
            else attribute.not_in(values)
        )
    if comparison_operator is Operator.CONTAINS:
        return attribute.contains(_text_value(attribute, comparison.value), autoescape=True)
    if comparison_operator is Operator.STARTS_WITH:
        return attribute.startswith(_text_value(attribute, comparison.value), autoescape=True)
    if comparison_operator is Operator.ENDS_WITH:
        return attribute.endswith(_text_value(attribute, comparison.value), autoescape=True)
    value = coerce_value(attribute, comparison.value)
    if value is None:
        if comparison_operator is Operator.EQ:
            return attribute.is_(None)
        if comparison_operator is Operator.NE:
            return attribute.is_not(None)
        message = f"Field '{comparison.field}' cannot be compared with null."
        raise BadRequestException(message)
    return _COMPARATORS[comparison_operator](attribute, value)


def build_clause(entity_type: type, criteria: Criteria) -> ColumnElement[bool]:
    """Builds the WHERE expression for a criteria tree.

    Raises:
        BadRequestException: For unknown fields or values that do not fit the column type.
    """
    if isinstance(criteria, Comparison):
        return _comparison_clause(entity_type, criteria)
    if isinstance(criteria, And):
        return and_(*(build_clause(entity_type, operand) for operand in criteria.operands))
    if isinstance(criteria, Or):
        return or_(*(build_clause(entity_type, operand) for operand in criteria.operands))
    if isinstance(criteria, Not):
        return not_(build_clause(entity_type, criteria.operand))
    message = f"Unsupported criteria '{type(criteria).__name__}'."
    raise BadRequestException(message)


def order_clauses(entity_type: type, sorts: tuple[Sort, ...]) -> list[ColumnElement[Any]]:
    """Builds ORDER BY expressions for `sorts`."""
    clauses: list[ColumnElement[Any]] = []
    for sort in sorts:
        attribute = attribute_for(entity_type, sort.field)
        clauses.append(attribute.desc() if sort.descending else attribute.asc())
    return clauses


def apply_specification[T](
    statement: Select[Any],
    entity_type: type[T],
    specification: Specification[T] | None,
    *,
    with_window: bool = True,
) -> Select[Any]:
    """Adds the specification's criteria, ordering and window to `statement`."""
    if specification is None:
        return statement
    if specification.criteria is not None:
        statement = statement.where(build_clause(entity_type, specification.criteria))
    clauses = order_clauses(entity_type, specification.sorts)
    if clauses:
        statement = statement.order_by(*clauses)
    if with_window:
        if specification.skip is not None:
            statement = statement.offset(specification.skip)
        if specification.take is not None:
            statement = statement.limit(specification.take)
    return statement
