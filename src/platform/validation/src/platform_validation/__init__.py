"""Request validation registry and mediator behavior built on pydantic."""

from platform_validation.behavior import RequestValidationBehavior
from platform_validation.di import ValidationProvider
from platform_validation.extensions import ensure_valid, handle_validation, validate_all
from platform_validation.registry import ValidatorRegistry, request_type_of
from platform_validation.results import (
    RequestValidationException,
    ValidationFailure,
    ValidationResult,
)
from platform_validation.validators import PydanticValidator, RuleBuilder, RuleValidator, Validator

__all__ = [
    "PydanticValidator",
    "RequestValidationBehavior",
    "RequestValidationException",
    "RuleBuilder",
    "RuleValidator",
    "ValidationFailure",
    "ValidationProvider",
    "ValidationResult",
    "Validator",
    "ValidatorRegistry",
    "ensure_valid",
    "handle_validation",
    "request_type_of",
    "validate_all",
]
