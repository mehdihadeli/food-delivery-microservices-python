"""Starts and stops the messaging infrastructure with the application."""

from logging import getLogger
from typing import Self

from faststream.rabbit import RabbitBroker
from faststream_outbox import OutboxBroker

from platform_messaging.options import RabbitMqOptions
from platform_messaging.topology import MessageTopology, provision_topology

logger = getLogger(__name__)


class MessagingHost:
    """Owns the RabbitMQ broker and the outbox broker lifecycle.

    Start order: provision the topology, start RabbitMQ consumers, then the outbox workers, so
    relayed messages always find their exchange. Stop order is the reverse, letting in-flight
    outbox rows finish before the connection closes.

    Wire it into FastAPI with the lifespan:

        async with host:
            yield
    """

    def __init__(
        self,
        *,
        rabbit: RabbitBroker | None,
        outbox: OutboxBroker | None,
        topology: MessageTopology,
        options: RabbitMqOptions,
    ) -> None:
        self._rabbit = rabbit
        self._outbox = outbox
        self._topology = topology
        self._options = options
        self._started = False

    @property
    def started(self) -> bool:
        return self._started

    async def start(self) -> None:
        """Connects, provisions and starts consumers. Calling it twice has no effect."""
        if self._started:
            return
        if self._rabbit is not None:
            if self._options.auto_config_messages_topology:
                await provision_topology(self._rabbit, self._topology)
            await self._rabbit.start()
        if self._outbox is not None:
            await self._outbox.start()
        self._started = True
        logger.info("Messaging started")

    async def stop(self) -> None:
        """Stops workers and closes connections; safe to call when not started."""
        if not self._started:
            return
        self._started = False
        try:
            if self._outbox is not None:
                await self._outbox.stop()
        finally:
            if self._rabbit is not None:
                await self._rabbit.stop()
        logger.info("Messaging stopped")

    async def __aenter__(self) -> Self:
        await self.start()
        return self

    async def __aexit__(self, *_args: object) -> None:
        await self.stop()
