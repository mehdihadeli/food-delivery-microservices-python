"""Backend-neutral query criteria.

A `Specification` describes which entities to load as plain data. Each persistence package
(SQLAlchemy, MongoDB) translates the same tree into its native query, so handlers stay
independent of the storage engine.
"""

from dataclasses import dataclass, replace
from enum import StrEnum


class Operator(StrEnum):
    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GE = "ge"
    LT = "lt"
    LE = "le"
    IN = "in"
    NOT_IN = "not_in"
    CONTAINS = "contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"


@dataclass(frozen=True, slots=True)
class Criteria:
    """Base node. Combine nodes with `&`, `|` and `~`."""

    def __and__(self, other: "Criteria") -> "Criteria":
        return And(operands=(self, other))

    def __or__(self, other: "Criteria") -> "Criteria":
        return Or(operands=(self, other))

    def __invert__(self) -> "Criteria":
        return Not(operand=self)


@dataclass(frozen=True, slots=True)
class Comparison(Criteria):
    field: str
    operator: Operator
    value: object


@dataclass(frozen=True, slots=True)
class And(Criteria):
    operands: tuple[Criteria, ...]


@dataclass(frozen=True, slots=True)
class Or(Criteria):
    operands: tuple[Criteria, ...]


@dataclass(frozen=True, slots=True)
class Not(Criteria):
    operand: Criteria


@dataclass(frozen=True, slots=True)
class Field:
    """Entry point for building comparisons: `Field("price").ge(10)`."""

    name: str

    def eq(self, value: object) -> Criteria:
        return Comparison(self.name, Operator.EQ, value)

    def ne(self, value: object) -> Criteria:
        return Comparison(self.name, Operator.NE, value)

    def gt(self, value: object) -> Criteria:
        return Comparison(self.name, Operator.GT, value)

    def ge(self, value: object) -> Criteria:
        return Comparison(self.name, Operator.GE, value)

    def lt(self, value: object) -> Criteria:
        return Comparison(self.name, Operator.LT, value)

    def le(self, value: object) -> Criteria:
        return Comparison(self.name, Operator.LE, value)

    def is_in(self, values: tuple[object, ...] | list[object]) -> Criteria:
        return Comparison(self.name, Operator.IN, tuple(values))

    def not_in(self, values: tuple[object, ...] | list[object]) -> Criteria:
        return Comparison(self.name, Operator.NOT_IN, tuple(values))

    def contains(self, value: str) -> Criteria:
        return Comparison(self.name, Operator.CONTAINS, value)

    def starts_with(self, value: str) -> Criteria:
        return Comparison(self.name, Operator.STARTS_WITH, value)

    def ends_with(self, value: str) -> Criteria:
        return Comparison(self.name, Operator.ENDS_WITH, value)

    def is_null(self) -> Criteria:
        return Comparison(self.name, Operator.EQ, None)

    def is_not_null(self) -> Criteria:
        return Comparison(self.name, Operator.NE, None)


@dataclass(frozen=True, slots=True)
class Sort:
    field: str
    descending: bool = False


@dataclass(frozen=True, slots=True)
class Specification[T]:
    """Immutable query description: criteria, ordering and an optional window."""

    criteria: Criteria | None = None
    sorts: tuple[Sort, ...] = ()
    skip: int | None = None
    take: int | None = None

    def where(self, criteria: Criteria) -> "Specification[T]":
        combined = criteria if self.criteria is None else self.criteria & criteria
        return replace(self, criteria=combined)

    def order_by(self, field: str, *, descending: bool = False) -> "Specification[T]":
        return replace(self, sorts=(*self.sorts, Sort(field=field, descending=descending)))

    def window(self, *, skip: int | None = None, take: int | None = None) -> "Specification[T]":
        return replace(self, skip=skip, take=take)
