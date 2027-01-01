"""Application exception hierarchy.

Every exception carries the HTTP status it should be reported with, so a single global
handler (see `platform-web`) can translate any exception raised anywhere in the
application into an RFC 7807 problem-details response.
"""

from collections.abc import Sequence
from http import HTTPStatus

from platform_abstractions.domain import BusinessRule


class CustomException(Exception):  # noqa: N818 - mirrors the exception family name used across services
    """Base class for exceptions that map to an HTTP status.

    Args:
        message: Human readable description, reported as the problem `detail`.
        status_code: HTTP status reported to API callers.
        errors: Optional additional error messages (for example per-field validation errors).
        cause: Optional underlying exception, chained as `__cause__`.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int = HTTPStatus.INTERNAL_SERVER_ERROR,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = int(status_code)
        self.errors: tuple[str, ...] = tuple(errors)
        if cause is not None:
            self.__cause__ = cause

    @property
    def title(self) -> str:
        """Short, stable problem title: the exception type name."""
        return type(self).__name__


class ApiException(CustomException):
    """An error raised while handling an API request."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = HTTPStatus.BAD_REQUEST,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, errors=errors, cause=cause)


class BadRequestException(CustomException):
    def __init__(
        self,
        message: str,
        *,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=HTTPStatus.BAD_REQUEST, errors=errors, cause=cause)


class ValidationException(BadRequestException):
    """A request failed validation; `errors` holds one message per failure."""


class NotFoundException(CustomException):
    def __init__(
        self,
        message: str,
        *,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=HTTPStatus.NOT_FOUND, errors=errors, cause=cause)


class ConflictException(CustomException):
    def __init__(
        self,
        message: str,
        *,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=HTTPStatus.CONFLICT, errors=errors, cause=cause)


class UnAuthorizedException(CustomException):
    def __init__(
        self,
        message: str = "Authentication is required.",
        *,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=HTTPStatus.UNAUTHORIZED, errors=errors, cause=cause)


class ForbiddenException(CustomException):
    def __init__(
        self,
        message: str = "You do not have permission to perform this action.",
        *,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=HTTPStatus.FORBIDDEN, errors=errors, cause=cause)


class IdentityException(CustomException):
    """An identity-provider or token problem (defaults to 400)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = HTTPStatus.BAD_REQUEST,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, errors=errors, cause=cause)


class HttpResponseException(CustomException):
    """A downstream HTTP call failed; keeps the remote body and headers for diagnostics."""

    def __init__(
        self,
        content: str,
        *,
        status_code: int,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(content, status_code=status_code)
        self.content = content
        self.headers: dict[str, str] = dict(headers or {})


class AppException(CustomException):
    """Application-layer failure (defaults to 400)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = HTTPStatus.BAD_REQUEST,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, errors=errors, cause=cause)

    @classmethod
    def bad_request(cls, message: str) -> "AppException":
        return cls(message, status_code=HTTPStatus.BAD_REQUEST)

    @classmethod
    def not_found(cls, message: str) -> "AppException":
        return cls(message, status_code=HTTPStatus.NOT_FOUND)


class ConflictAppException(AppException):
    def __init__(self, message: str, *, errors: Sequence[str] = ()) -> None:
        super().__init__(message, status_code=HTTPStatus.CONFLICT, errors=errors)


class NotFoundAppException(AppException):
    def __init__(self, message: str, *, errors: Sequence[str] = ()) -> None:
        super().__init__(message, status_code=HTTPStatus.NOT_FOUND, errors=errors)


class DomainException(CustomException):
    """A domain invariant was violated (defaults to 400)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = HTTPStatus.BAD_REQUEST,
        rule_type: str | None = None,
        errors: Sequence[str] = (),
        cause: BaseException | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, errors=errors, cause=cause)
        self.rule_type = rule_type


class ConflictDomainException(DomainException):
    def __init__(self, message: str, *, errors: Sequence[str] = ()) -> None:
        super().__init__(message, status_code=HTTPStatus.CONFLICT, errors=errors)


class NotFoundDomainException(DomainException):
    def __init__(self, message: str, *, errors: Sequence[str] = ()) -> None:
        super().__init__(message, status_code=HTTPStatus.NOT_FOUND, errors=errors)


class BusinessRuleValidationException(DomainException):
    """A `BusinessRule` was broken; carries the rule for diagnostics."""

    def __init__(self, rule: BusinessRule) -> None:
        rule_type = type(rule).__name__
        super().__init__(rule.message, status_code=rule.status, rule_type=rule_type)
        self.rule = rule
        self.details = f"{rule_type}: {rule.message}"

    def __str__(self) -> str:
        return self.details


class ConcurrencyException(ConflictException):
    """Another writer modified the aggregate since it was read."""

    def __init__(self, entity_id: object) -> None:
        super().__init__(f"Concurrency conflict while saving entity '{entity_id}'.")
        self.entity_id = entity_id


class InvalidAmountException(BadRequestException):
    def __init__(self, message: str = "Amount is invalid.") -> None:
        super().__init__(message)


class InvalidCurrencyException(BadRequestException):
    def __init__(self, message: str = "Currency is invalid.") -> None:
        super().__init__(message)


class InvalidDateException(BadRequestException):
    def __init__(self, message: str = "Date is invalid.") -> None:
        super().__init__(message)


class InvalidEmailException(BadRequestException):
    def __init__(self, message: str = "Email address is invalid.") -> None:
        super().__init__(message)


class InvalidPhoneNumberException(BadRequestException):
    def __init__(self, message: str = "Phone number is invalid.") -> None:
        super().__init__(message)
