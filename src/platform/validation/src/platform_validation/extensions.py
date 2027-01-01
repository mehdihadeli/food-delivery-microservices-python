"""Helpers turning validator output into exceptions."""

from collections.abc import Iterable

from platform_validation.results import RequestValidationException, ValidationResult
from platform_validation.validators import Validator


async def validate_all[T](request: T, validators: Iterable[Validator[T]]) -> ValidationResult:
    """Runs all validators and merges their failures."""
    return ValidationResult.combine([await validator.validate(request) for validator in validators])


async def ensure_valid[T](request: T, validators: Iterable[Validator[T]]) -> T:
    """Returns the request when valid; otherwise raises `RequestValidationException`."""
    result = await validate_all(request, validators)
    if not result.is_valid:
        raise RequestValidationException(type(request), result.failures)
    return request


async def handle_validation[T](validator: Validator[T], request: T) -> T:
    """Validates a request with one validator (equivalent of ``HandleValidationAsync``)."""
    return await ensure_valid(request, [validator])
