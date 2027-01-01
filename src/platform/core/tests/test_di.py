from dataclasses import dataclass

from dishka import Provider, Scope, make_async_container

from platform_abstractions.commands import Command
from platform_abstractions.events import EventHandler, InternalEventBus
from platform_core.behaviors import LoggingBehavior
from platform_core.di import CoreProvider
from platform_core.event_bus import EventHandlerRegistry
from platform_core.events import DomainEventBase
from platform_core.ids import SnowflakeIdGenerator
from platform_core.mediator import MediatorCommandBus, register_behaviors, register_handlers


class Counter:
    def __init__(self) -> None:
        self.value = 0


@dataclass
class Increment(Command[int]):
    by: int


class IncrementHandler:
    def __init__(self, counter: Counter) -> None:
        self._counter = counter

    async def handle(self, command: Increment) -> int:
        self._counter.value += command.by
        return self._counter.value


@dataclass(frozen=True, kw_only=True)
class Ticked(DomainEventBase):
    pass


class TickHandler(EventHandler[Ticked]):
    def __init__(self, counter: Counter) -> None:
        self._counter = counter

    async def handle(self, event: Ticked) -> None:
        self._counter.value += 100


def make_container(registry: EventHandlerRegistry | None = None):
    app = Provider(scope=Scope.REQUEST)
    app.provide(Counter)
    app.provide(IncrementHandler)
    app.provide(TickHandler)
    app.provide(LoggingBehavior)
    return make_async_container(CoreProvider(registry=registry, worker_id=2), app)


async def should_resolve_handlers_with_request_scoped_dependencies_when_sending_command() -> None:
    register_handlers(IncrementHandler)
    register_behaviors(LoggingBehavior)
    container = make_container()

    async with container() as request:
        bus = await request.get(MediatorCommandBus)
        first = await bus.send(Increment(by=2))
        second = await bus.send(Increment(by=3))

    assert (first, second) == (2, 5)
    await container.close()


async def should_isolate_state_when_requests_use_different_scopes() -> None:
    register_handlers(IncrementHandler)
    container = make_container()

    async with container() as first_request:
        await (await first_request.get(MediatorCommandBus)).send(Increment(by=5))
    async with container() as second_request:
        result = await (await second_request.get(MediatorCommandBus)).send(Increment(by=1))

    assert result == 1
    await container.close()


async def should_dispatch_events_to_request_scoped_handlers_when_publishing_on_internal_bus() -> (
    None
):
    registry = EventHandlerRegistry()
    registry.register(TickHandler)
    container = make_container(registry)

    async with container() as request:
        bus = await request.get(InternalEventBus)
        await bus.publish(Ticked())
        counter = await request.get(Counter)

    assert counter.value == 100
    await container.close()


async def should_provide_singleton_id_generator_when_container_is_built() -> None:
    container = make_container()

    first = await container.get(SnowflakeIdGenerator)
    second = await container.get(SnowflakeIdGenerator)

    assert first is second
    await container.close()
