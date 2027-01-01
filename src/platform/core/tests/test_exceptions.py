from http import HTTPStatus

import pytest

from platform_abstractions.domain import BusinessRule, BusinessRuleWithException
from platform_core.domain.rules import check_rule
from platform_core.exceptions import (
    AppException,
    BadRequestException,
    BusinessRuleValidationException,
    ConcurrencyException,
    ConflictAppException,
    ConflictDomainException,
    CustomException,
    DomainException,
    ForbiddenException,
    HttpResponseException,
    IdentityException,
    InvalidAmountException,
    NotFoundAppException,
    NotFoundDomainException,
    NotFoundException,
    UnAuthorizedException,
    ValidationException,
)


class AlwaysBroken(BusinessRule):
    status = 422

    @property
    def message(self) -> str:
        return "always broken"

    def is_broken(self) -> bool:
        return True


class NeverBroken(AlwaysBroken):
    def is_broken(self) -> bool:
        return False


class BrokenWithCustomException(BusinessRuleWithException[NotFoundException]):
    @property
    def message(self) -> str:
        return "missing"

    @property
    def exception(self) -> NotFoundException:
        return NotFoundException("custom missing")

    def is_broken(self) -> bool:
        return True


@pytest.mark.parametrize(
    ("exception", "status"),
    [
        (CustomException("x"), HTTPStatus.INTERNAL_SERVER_ERROR),
        (AppException("x"), HTTPStatus.BAD_REQUEST),
        (BadRequestException("x"), HTTPStatus.BAD_REQUEST),
        (ValidationException("x"), HTTPStatus.BAD_REQUEST),
        (NotFoundException("x"), HTTPStatus.NOT_FOUND),
        (ConflictAppException("x"), HTTPStatus.CONFLICT),
        (NotFoundAppException("x"), HTTPStatus.NOT_FOUND),
        (DomainException("x"), HTTPStatus.BAD_REQUEST),
        (ConflictDomainException("x"), HTTPStatus.CONFLICT),
        (NotFoundDomainException("x"), HTTPStatus.NOT_FOUND),
        (UnAuthorizedException(), HTTPStatus.UNAUTHORIZED),
        (ForbiddenException(), HTTPStatus.FORBIDDEN),
        (IdentityException("x"), HTTPStatus.BAD_REQUEST),
        (ConcurrencyException(42), HTTPStatus.CONFLICT),
        (InvalidAmountException(), HTTPStatus.BAD_REQUEST),
    ],
)
def should_expose_expected_status_when_exception_is_created(
    exception: CustomException, status: int
) -> None:
    assert exception.status_code == status


def should_use_type_name_as_title_when_exception_is_created() -> None:
    assert NotFoundException("x").title == "NotFoundException"


def should_keep_errors_and_cause_when_provided() -> None:
    cause = ValueError("boom")

    exception = ValidationException("invalid", errors=["a", "b"], cause=cause)

    assert exception.errors == ("a", "b")
    assert exception.__cause__ is cause
    assert str(exception) == "invalid"


def should_create_app_exceptions_with_status_when_using_factories() -> None:
    assert AppException.bad_request("x").status_code == HTTPStatus.BAD_REQUEST
    assert AppException.not_found("x").status_code == HTTPStatus.NOT_FOUND


def should_keep_response_details_when_http_response_exception_is_created() -> None:
    exception = HttpResponseException("bad gateway", status_code=502, headers={"x": "1"})

    assert exception.status_code == 502
    assert exception.content == "bad gateway"
    assert exception.headers == {"x": "1"}


def should_raise_validation_exception_with_rule_when_rule_is_broken() -> None:
    with pytest.raises(BusinessRuleValidationException) as caught:
        check_rule(AlwaysBroken())

    assert caught.value.status_code == 422
    assert caught.value.rule_type == "AlwaysBroken"
    assert str(caught.value) == "AlwaysBroken: always broken"


def should_not_raise_when_rule_is_satisfied() -> None:
    check_rule(NeverBroken())


def should_raise_custom_exception_when_rule_supplies_one() -> None:
    with pytest.raises(NotFoundException, match="custom missing"):
        check_rule(BrokenWithCustomException())
