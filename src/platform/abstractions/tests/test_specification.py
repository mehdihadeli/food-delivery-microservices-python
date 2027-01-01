from platform_abstractions.specification import (
    And,
    Comparison,
    Field,
    Not,
    Operator,
    Or,
    Sort,
    Specification,
)


def should_build_comparison_when_using_field_helpers() -> None:
    criteria = Field("price").ge(10)

    assert criteria == Comparison("price", Operator.GE, 10)


def should_compose_criteria_when_using_boolean_operators() -> None:
    left = Field("a").eq(1)
    right = Field("b").eq(2)

    assert (left & right) == And(operands=(left, right))
    assert (left | right) == Or(operands=(left, right))
    assert ~left == Not(operand=left)


def should_use_equality_to_none_when_checking_null() -> None:
    assert Field("x").is_null() == Comparison("x", Operator.EQ, None)
    assert Field("x").is_not_null() == Comparison("x", Operator.NE, None)


def should_store_values_as_tuple_when_building_in_criteria() -> None:
    criteria = Field("id").is_in([1, 2, 3])

    assert criteria == Comparison("id", Operator.IN, (1, 2, 3))


def should_and_criteria_when_where_is_called_twice() -> None:
    first = Field("a").eq(1)
    second = Field("b").eq(2)

    spec: Specification[object] = Specification().where(first).where(second)

    assert spec.criteria == And(operands=(first, second))


def should_keep_specification_immutable_when_chaining() -> None:
    base: Specification[object] = Specification()

    derived = base.order_by("name", descending=True).window(skip=5, take=10)

    assert base.sorts == ()
    assert derived.sorts == (Sort("name", descending=True),)
    assert (derived.skip, derived.take) == (5, 10)
