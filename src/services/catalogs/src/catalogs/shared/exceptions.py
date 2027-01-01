"""Domain errors that do not belong to one aggregate."""

from http import HTTPStatus

from platform_core.exceptions import DomainException


class InvalidValueException(DomainException):
    """A value object or an aggregate rejected its input (reported as 422)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=HTTPStatus.UNPROCESSABLE_ENTITY)
