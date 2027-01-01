"""Mediator behavior that validates requests before their handler runs."""

from collections.abc import Awaitable, Callable
from logging import getLogger
from typing import Any

from platform_core.resolver import DependencyResolver
from platform_validation.extensions import ensure_valid
from platform_validation.registry import ValidatorRegistry

logger = getLogger(__name__)


class RequestValidationBehavior:
    """Runs every validator registered for the request; throws `RequestValidationException`.

    Requests without validators pass straight through. Register it with
    ``register_behaviors`` ahead of transactional behaviors so invalid input never opens a
    transaction.
    """

    def __init__(self, resolver: DependencyResolver, registry: ValidatorRegistry) -> None:
        self._resolver = resolver
        self._registry = registry

    async def handle(self, request: Any, call_next: Callable[[], Awaitable[Any]]) -> Any:  # noqa: ANN401
        validator_types = self._registry.validator_types_for(request)
        if validator_types:
            logger.debug(
                "Validating %s with %d validator(s)", type(request).__name__, len(validator_types)
            )
            validators = [await self._resolver.resolve(vt) for vt in validator_types]
            await ensure_valid(request, validators)
        return await call_next()
