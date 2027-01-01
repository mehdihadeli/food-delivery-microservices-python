"""Maps request types to validator types (the registration step of FluentValidation scanning)."""

from collections import defaultdict
from types import get_original_bases
from typing import get_args, get_origin

from platform_validation.validators import Validator


def request_type_of(validator_type: type[Validator]) -> type:
    """Reads ``T`` from ``class MyValidator(Validator[T])`` anywhere in the class hierarchy."""
    for cls in validator_type.__mro__:
        for base in get_original_bases(cls):
            origin = get_origin(base)
            if isinstance(origin, type) and issubclass(origin, Validator):
                (argument, *_) = get_args(base) or (None,)
                if isinstance(argument, type):
                    return argument
    message = f"Cannot infer the request type of {validator_type.__name__}; pass request_type."
    raise TypeError(message)


class ValidatorRegistry:
    """Holds validator types per request type; several validators may target one request."""

    def __init__(self) -> None:
        self._by_request: dict[type, list[type[Validator]]] = defaultdict(list)

    def register(
        self, validator_type: type[Validator], *, request_type: type | None = None
    ) -> None:
        target = request_type or request_type_of(validator_type)
        if validator_type not in self._by_request[target]:
            self._by_request[target].append(validator_type)

    def register_all(self, *validator_types: type[Validator]) -> None:
        for validator_type in validator_types:
            self.register(validator_type)

    def validator_types_for(self, request: object) -> list[type[Validator]]:
        """Validators registered for the request's class or any of its base classes."""
        return [
            validator_type
            for request_type in type(request).__mro__
            for validator_type in self._by_request.get(request_type, ())
        ]

    @property
    def validator_types(self) -> list[type[Validator]]:
        return [vt for types in self._by_request.values() for vt in types]
