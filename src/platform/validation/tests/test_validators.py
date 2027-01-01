import re
from dataclasses import dataclass

import pytest
from pydantic import BaseModel, Field

from platform_validation import (
    PydanticValidator,
    RequestValidationException,
    RuleValidator,
    ValidationFailure,
    ValidationResult,
    ValidatorRegistry,
    ensure_valid,
    handle_validation,
    request_type_of,
    validate_all,
)


@dataclass
class CreateProduct:
    name: str | None
    price: float
    sku: str = "AB-123"
    tags: tuple[str, ...] = ("x",)


class CreateProductValidator(RuleValidator[CreateProduct]):
    def __init__(self) -> None:
        super().__init__()
        self.rule_for("name", lambda r: r.name).not_empty().max_length(5)
        self.rule_for("price", lambda r: r.price).greater_than(0).less_than_or_equal_to(100)
        self.rule_for("sku", lambda r: r.sku).matches(r"[A-Z]{2}-\d{3}")
        self.rule_for("tags", lambda r: r.tags).not_empty()


class UniqueNameValidator(RuleValidator[CreateProduct]):
    def __init__(self, taken: set[str]) -> None:
        super().__init__()
        self.rule_for("name", lambda r: r.name).must(self._is_free, "Name already exists.")
        self._taken = taken

    async def _is_free(self, value: str | None, _: CreateProduct) -> bool:
        return value not in self._taken


async def should_return_valid_result_when_all_rules_pass() -> None:
    result = await CreateProductValidator().validate(CreateProduct(name="ok", price=5))

    assert result.is_valid
    assert result.failures == ()


async def should_report_each_failing_rule_when_request_is_invalid() -> None:
    request = CreateProduct(name="too long name", price=0, sku="bad", tags=())

    result = await CreateProductValidator().validate(request)

    assert {(f.field, f.message) for f in result.failures} == {
        ("name", "'name' must be at most 5 characters long."),
        ("price", "'price' must be greater than 0."),
        ("sku", "'sku' is not in the correct format."),
        ("tags", "'tags' must not be empty."),
    }


@pytest.mark.parametrize("value", [None, "", "   "])
async def should_fail_not_empty_when_value_is_missing_or_blank(value: str | None) -> None:
    result = await CreateProductValidator().validate(CreateProduct(name=value, price=1))

    assert any(f.field == "name" and "empty" in f.message for f in result.failures)


async def should_accept_zero_for_not_empty_when_value_is_numeric() -> None:
    class Rule(RuleValidator[CreateProduct]):
        def __init__(self) -> None:
            super().__init__()
            self.rule_for("price", lambda r: r.price).not_empty()

    assert (await Rule().validate(CreateProduct(name="a", price=0))).is_valid


async def should_support_async_predicates_when_using_must() -> None:
    validator = UniqueNameValidator(taken={"dup"})

    assert not (await validator.validate(CreateProduct(name="dup", price=1))).is_valid
    assert (await validator.validate(CreateProduct(name="new", price=1))).is_valid


async def should_use_custom_message_when_provided() -> None:
    class Rule(RuleValidator[CreateProduct]):
        def __init__(self) -> None:
            super().__init__()
            self.rule_for("price", lambda r: r.price).between(1, 10, "Price out of range")

    result = await Rule().validate(CreateProduct(name="a", price=11))

    assert result.failures == (ValidationFailure("price", "Price out of range"),)


async def should_check_bounds_when_using_comparison_rules() -> None:
    class Rule(RuleValidator[CreateProduct]):
        def __init__(self) -> None:
            super().__init__()
            self.rule_for("price", lambda r: r.price).greater_than_or_equal_to(5).less_than(10)
            self.rule_for("name", lambda r: r.name).min_length(2)
            self.rule_for("name", lambda r: r.name).not_none()

    assert (await Rule().validate(CreateProduct(name="ab", price=5))).is_valid
    assert len((await Rule().validate(CreateProduct(name="a", price=10))).failures) == 2


class Quantity(BaseModel):
    amount: int = Field(gt=0)
    unit: str = Field(min_length=1)


async def should_report_constraint_violations_when_model_was_constructed_unchecked() -> None:
    unchecked = Quantity.model_construct(amount=-1, unit="")

    result = await PydanticValidator(Quantity).validate(unchecked)

    assert {f.field for f in result.failures} == {"amount", "unit"}


async def should_pass_when_pydantic_instance_is_valid() -> None:
    result = await PydanticValidator(Quantity).validate(Quantity(amount=1, unit="kg"))

    assert result.is_valid


async def should_merge_failures_when_running_multiple_validators() -> None:
    request = CreateProduct(name="dup", price=0)

    result = await validate_all(
        request, [CreateProductValidator(), UniqueNameValidator(taken={"dup"})]
    )

    assert {f.message for f in result.failures} >= {"Name already exists."}
    assert len(result.failures) == 2


async def should_raise_request_validation_exception_when_request_is_invalid() -> None:
    with pytest.raises(RequestValidationException) as error:
        await ensure_valid(CreateProduct(name="", price=1), [CreateProductValidator()])

    assert error.value.status_code == 400
    assert str(error.value) == "Validation failed for type CreateProduct"
    assert error.value.errors == ("name: 'name' must not be empty.",)
    assert error.value.failures[0].field == "name"


async def should_return_request_when_handle_validation_succeeds() -> None:
    request = CreateProduct(name="ok", price=1)

    assert await handle_validation(CreateProductValidator(), request) is request


def should_infer_request_type_when_validator_subclasses_generic_base() -> None:
    assert request_type_of(CreateProductValidator) is CreateProduct


def should_infer_request_type_through_intermediate_base() -> None:
    class Derived(CreateProductValidator): ...

    assert request_type_of(Derived) is CreateProduct


def should_raise_when_request_type_cannot_be_inferred() -> None:
    class Untyped(RuleValidator): ...

    with pytest.raises(TypeError, match=re.escape("Untyped")):
        request_type_of(Untyped)


def should_return_registered_validators_for_request_and_subclasses() -> None:
    @dataclass
    class SpecialProduct(CreateProduct): ...

    registry = ValidatorRegistry()
    registry.register_all(CreateProductValidator, UniqueNameValidator)
    registry.register(CreateProductValidator)

    assert registry.validator_types_for(SpecialProduct(name="a", price=1)) == [
        CreateProductValidator,
        UniqueNameValidator,
    ]
    assert registry.validator_types_for(object()) == []
    assert registry.validator_types == [CreateProductValidator, UniqueNameValidator]


def should_combine_results_when_merging() -> None:
    first = ValidationResult((ValidationFailure("a", "x"),))

    assert ValidationResult.combine([first, ValidationResult()]).failures == first.failures
    assert str(ValidationFailure("", "plain")) == "plain"
