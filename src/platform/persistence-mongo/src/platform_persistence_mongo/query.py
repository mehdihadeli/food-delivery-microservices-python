"""Translates backend-neutral specifications into MongoDB filters and sort orders."""

import re
from typing import TYPE_CHECKING, Any, cast

from pymongo import ASCENDING, DESCENDING

from platform_abstractions.specification import (
    And,
    Comparison,
    Criteria,
    Not,
    Operator,
    Or,
    Sort,
)
from platform_core.exceptions import BadRequestException
from platform_persistence_mongo.codec import ID_ELEMENT, EntityCodec

if TYPE_CHECKING:
    from collections.abc import Iterable

_COMPARISON_OPERATORS: dict[Operator, str] = {
    Operator.EQ: "$eq",
    Operator.NE: "$ne",
    Operator.GT: "$gt",
    Operator.GE: "$gte",
    Operator.LT: "$lt",
    Operator.LE: "$lte",
}


def _text_pattern(operator: Operator, text: str) -> str:
    escaped = re.escape(text)
    if operator is Operator.STARTS_WITH:
        return f"^{escaped}"
    if operator is Operator.ENDS_WITH:
        return f"{escaped}$"
    return escaped


def _comparison_filter(codec: EntityCodec[Any], comparison: Comparison) -> dict[str, Any]:
    field = codec.field(comparison.field)
    operator = comparison.operator
    if operator in (Operator.IN, Operator.NOT_IN):
        if isinstance(comparison.value, str) or not hasattr(comparison.value, "__iter__"):
            message = f"Field '{comparison.field}' needs a list of values."
            raise BadRequestException(message)
        items = cast("Iterable[object]", comparison.value)
        values = [codec.coerce(comparison.field, item) for item in items]
        return {field.element: {"$in" if operator is Operator.IN else "$nin": values}}
    if operator in (Operator.CONTAINS, Operator.STARTS_WITH, Operator.ENDS_WITH):
        if not codec.is_text(comparison.field):
            message = f"Text matching is not supported for field '{comparison.field}'."
            raise BadRequestException(message)
        pattern = _text_pattern(operator, str(comparison.value))
        return {field.element: {"$regex": pattern}}
    value = codec.coerce(comparison.field, comparison.value)
    if value is None and operator not in (Operator.EQ, Operator.NE):
        message = f"Field '{comparison.field}' cannot be compared with null."
        raise BadRequestException(message)
    return {field.element: {_COMPARISON_OPERATORS[operator]: value}}


def build_filter(codec: EntityCodec[Any], criteria: Criteria | None) -> dict[str, Any]:
    """Builds the filter document for a criteria tree; ``{}`` (match all) for None.

    Raises:
        BadRequestException: For unknown fields or values that do not fit the field type.
    """
    if criteria is None:
        return {}
    if isinstance(criteria, Comparison):
        return _comparison_filter(codec, criteria)
    if isinstance(criteria, And):
        return {"$and": [build_filter(codec, operand) for operand in criteria.operands]}
    if isinstance(criteria, Or):
        return {"$or": [build_filter(codec, operand) for operand in criteria.operands]}
    if isinstance(criteria, Not):
        return {"$nor": [build_filter(codec, criteria.operand)]}
    message = f"Unsupported criteria '{type(criteria).__name__}'."
    raise BadRequestException(message)


def build_sort(codec: EntityCodec[Any], sorts: tuple[Sort, ...]) -> list[tuple[str, int]]:
    """Builds the sort list. The identity is always the last key, so pages never overlap.

    Raises:
        BadRequestException: When a sort names an unknown field.
    """
    ordered: list[tuple[str, int]] = []
    for sort in sorts:
        element = codec.field(sort.field).element
        ordered.append((element, DESCENDING if sort.descending else ASCENDING))
    if all(element != ID_ELEMENT for element, _ in ordered):
        ordered.append((ID_ELEMENT, ASCENDING))
    return ordered
