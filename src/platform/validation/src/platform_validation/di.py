"""Dishka provider registering validators and the validation behavior."""

from dishka import Provider, Scope

from platform_validation.behavior import RequestValidationBehavior
from platform_validation.registry import ValidatorRegistry
from platform_validation.validators import Validator


class ValidationProvider(Provider):
    """Registers the given validator classes (request scoped) and the behavior."""

    def __init__(self, *validator_types: type[Validator]) -> None:
        super().__init__()
        self._registry = ValidatorRegistry()
        self._registry.register_all(*validator_types)
        self.provide(lambda: self._registry, provides=ValidatorRegistry, scope=Scope.APP)
        self.provide(RequestValidationBehavior, scope=Scope.REQUEST)
        for validator_type in validator_types:
            self.provide(validator_type, scope=Scope.REQUEST)

    @property
    def registry(self) -> ValidatorRegistry:
        return self._registry
