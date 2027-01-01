from dataclasses import dataclass

import pytest
from dishka import Provider, Scope, make_async_container

from platform_abstractions.commands import Command
from platform_core.di import CoreProvider
from platform_core.exceptions import ValidationException
from platform_core.mediator import ScopedMediator, register_behaviors, register_handlers
from platform_core.resolver import DishkaResolver, FactoryResolver
from platform_validation import (
    RequestValidationBehavior,
    RuleValidator,
    ValidationProvider,
    ValidatorRegistry,
)


@dataclass
class Rename(Command[str]):
    name: str


class RenameValidator(RuleValidator[Rename]):
    def __init__(self) -> None:
        super().__init__()
        self.rule_for("name", lambda r: r.name).not_empty()


class RenameHandler:
    calls = 0

    async def handle(self, request: Rename) -> str:
        RenameHandler.calls += 1
        return request.name.upper()


@dataclass
class Untouched(Command[str]):
    value: str


class UntouchedHandler:
    async def handle(self, request: Untouched) -> str:
        return request.value


@pytest.fixture
def mediator() -> ScopedMediator:
    registry = ValidatorRegistry()
    registry.register(RenameValidator)
    resolver = FactoryResolver({RequestValidationBehavior: lambda: None})
    resolver = FactoryResolver(
        {
            RequestValidationBehavior: lambda: RequestValidationBehavior(resolver, registry),
        }
    )
    RenameHandler.calls = 0
    register_handlers(RenameHandler, UntouchedHandler)
    register_behaviors(RequestValidationBehavior)
    return ScopedMediator(resolver)


async def should_run_handler_when_request_is_valid(mediator: ScopedMediator) -> None:
    assert await mediator.send(Rename(name="ada")) == "ADA"


async def should_reject_request_and_skip_handler_when_invalid(mediator: ScopedMediator) -> None:
    with pytest.raises(ValidationException) as error:
        await mediator.send(Rename(name=""))

    assert error.value.errors == ("name: 'name' must not be empty.",)
    assert RenameHandler.calls == 0


async def should_pass_through_when_no_validator_is_registered(mediator: ScopedMediator) -> None:
    assert await mediator.send(Untouched(value="x")) == "x"


async def should_validate_through_dishka_when_using_provider() -> None:
    provider = ValidationProvider(RenameValidator)
    handlers = Provider()
    handlers.provide(RenameHandler, scope=Scope.REQUEST)
    container = make_async_container(CoreProvider(), provider, handlers)
    register_handlers(RenameHandler)
    register_behaviors(RequestValidationBehavior)

    async with container() as scope:
        mediator = ScopedMediator(DishkaResolver(scope))
        assert await mediator.send(Rename(name="bob")) == "BOB"
        with pytest.raises(ValidationException):
            await mediator.send(Rename(name=" "))

    await container.close()
    assert provider.registry.validator_types == [RenameValidator]
