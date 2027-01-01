from collections.abc import AsyncIterator
from contextlib import suppress
from unittest.mock import AsyncMock

from dishka import Provider, Scope, make_async_container, provide
from faststream.rabbit import RabbitBroker
from faststream_outbox import OutboxBroker
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from platform_abstractions.messages import (
    BusDirectPublisher,
    ExternalEventBus,
    MessagePersistenceService,
)
from platform_core.di import CoreProvider
from platform_messaging.di import MessagingProvider
from platform_messaging.host import MessagingHost
from platform_messaging.options import MessagingOptions, RabbitMqOptions
from platform_messaging.outbox import (
    InProcessMessagePersistenceService,
    OutboxMessagePersistenceService,
)
from platform_messaging.rabbit import FastStreamDirectPublisher
from platform_messaging.topology import MessageTopology


class DiInvoicePaid:
    pass


class SqlProvider(Provider):
    """Stands in for `PostgresProvider`: an engine and a request session."""

    @provide(scope=Scope.APP)
    async def engine(self) -> AsyncIterator[AsyncEngine]:
        engine = create_async_engine("sqlite+aiosqlite://")
        yield engine
        await engine.dispose()

    @provide(scope=Scope.REQUEST)
    async def session(self, engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
        async with AsyncSession(engine) as session:
            yield session


def _provider(*, outbox_enabled: bool) -> MessagingProvider:
    return MessagingProvider(
        rabbit_options=RabbitMqOptions(host="localhost"),
        messaging_options=MessagingOptions(outbox_enabled=outbox_enabled),
        consumes=[DiInvoicePaid],
    )


async def should_wire_the_outbox_when_it_is_enabled() -> None:
    container = make_async_container(CoreProvider(), SqlProvider(), _provider(outbox_enabled=True))
    try:
        host = await container.get(MessagingHost)
        topology = await container.get(MessageTopology)
        outbox = await container.get(OutboxBroker)
        async with container() as request:
            persistence = await request.get(MessagePersistenceService)
            bus = await request.get(ExternalEventBus)

        assert isinstance(persistence, OutboxMessagePersistenceService)
        assert bus is not None
        assert isinstance(outbox, OutboxBroker)
        assert host is await container.get(MessagingHost)
        assert [listener.queue_name for listener in topology.listeners] == ["di_invoice_paid"]
    finally:
        await container.close()


async def should_run_in_process_when_the_outbox_is_disabled() -> None:
    container = make_async_container(CoreProvider(), _provider(outbox_enabled=False))
    try:
        async with container() as request:
            persistence = await request.get(MessagePersistenceService)

        publisher = await container.get(BusDirectPublisher)
        assert isinstance(persistence, InProcessMessagePersistenceService)
        assert isinstance(publisher, FastStreamDirectPublisher)
        assert isinstance(await container.get(RabbitBroker), RabbitBroker)
    finally:
        await container.close()


async def should_start_and_stop_each_broker_once_when_the_host_is_reused() -> None:
    rabbit, outbox = AsyncMock(), AsyncMock()
    host = MessagingHost(
        rabbit=rabbit,
        outbox=outbox,
        topology=MessageTopology(),
        options=RabbitMqOptions(host="localhost", auto_config_messages_topology=False),
    )

    await host.start()
    await host.start()
    assert host.started is True
    await host.stop()
    await host.stop()

    rabbit.start.assert_awaited_once()
    outbox.start.assert_awaited_once()
    outbox.stop.assert_awaited_once()
    rabbit.stop.assert_awaited_once()


async def should_stop_rabbit_when_the_outbox_fails_to_stop() -> None:
    rabbit, outbox = AsyncMock(), AsyncMock()
    outbox.stop.side_effect = RuntimeError("stuck")
    host = MessagingHost(
        rabbit=rabbit,
        outbox=outbox,
        topology=MessageTopology(),
        options=RabbitMqOptions(host="localhost", auto_config_messages_topology=False),
    )
    await host.start()

    with suppress(RuntimeError):
        await host.stop()

    rabbit.stop.assert_awaited_once()
