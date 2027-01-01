import pytest

from platform_abstractions.specification import And, Comparison, Not, Operator, Or, Sort
from platform_core.exceptions import BadRequestException
from platform_core.page_filters import parse_filters, parse_sorts


def should_return_none_when_filter_is_blank() -> None:
    assert parse_filters(None) is None
    assert parse_filters("  ") is None
    assert parse_filters(" , ") is None


@pytest.mark.parametrize(
    ("expression", "operator"),
    [
        ("price==10", Operator.EQ),
        ("price!=10", Operator.NE),
        ("price>10", Operator.GT),
        ("price>=10", Operator.GE),
        ("price<10", Operator.LT),
        ("price<=10", Operator.LE),
        ("price@=10", Operator.CONTAINS),
        ("price_=10", Operator.STARTS_WITH),
        ("price_-=10", Operator.ENDS_WITH),
    ],
)
def should_parse_operator_when_term_uses_it(expression: str, operator: Operator) -> None:
    criteria = parse_filters(expression)

    assert criteria == Comparison("price", operator, "10")


def should_negate_comparison_when_operator_is_negated_form() -> None:
    assert parse_filters("name!@=tea") == Not(Comparison("name", Operator.CONTAINS, "tea"))
    assert parse_filters("name!_=tea") == Not(Comparison("name", Operator.STARTS_WITH, "tea"))
    assert parse_filters("name!_-=tea") == Not(Comparison("name", Operator.ENDS_WITH, "tea"))


def should_combine_terms_with_and_when_several_terms_given() -> None:
    criteria = parse_filters("price>=10,name@=tea")

    assert criteria == And(
        operands=(
            Comparison("price", Operator.GE, "10"),
            Comparison("name", Operator.CONTAINS, "tea"),
        )
    )


def should_use_in_operator_when_equality_has_several_values() -> None:
    assert parse_filters("status==a|b") == Comparison("status", Operator.IN, ("a", "b"))
    assert parse_filters("status!=a|b") == Comparison("status", Operator.NOT_IN, ("a", "b"))


def should_or_comparisons_when_contains_has_several_values() -> None:
    criteria = parse_filters("name@=a|b")

    assert criteria == Or(
        operands=(
            Comparison("name", Operator.CONTAINS, "a"),
            Comparison("name", Operator.CONTAINS, "b"),
        )
    )


def should_keep_escaped_comma_when_value_contains_one() -> None:
    assert parse_filters(r"name==a\,b") == Comparison("name", Operator.EQ, "a,b")


@pytest.mark.parametrize("expression", ["price", "=5", "1bad==x", "a b==1"])
def should_raise_bad_request_when_term_is_malformed(expression: str) -> None:
    with pytest.raises(BadRequestException):
        parse_filters(expression)


def should_raise_bad_request_when_field_is_not_allowed() -> None:
    with pytest.raises(BadRequestException, match="not allowed"):
        parse_filters("secret==1", allowed_fields={"price"})
    with pytest.raises(BadRequestException, match="not allowed"):
        parse_sorts("secret", allowed_fields={"price"})


def should_parse_sorts_when_prefixed_with_direction() -> None:
    assert parse_sorts("-price,name,+id") == (
        Sort("price", descending=True),
        Sort("name"),
        Sort("id"),
    )


def should_return_empty_sorts_when_blank() -> None:
    assert parse_sorts(None) == ()
    assert parse_sorts(" , ") == ()
