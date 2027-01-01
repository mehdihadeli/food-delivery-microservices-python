"""RabbitMQ container; reset purges every queue (messages), keeping queues and bindings."""

import asyncio
from typing import ClassVar

from testcontainers.community.rabbitmq import RabbitMqContainer

from platform_testing.containers.base import ContainerFixture
from platform_testing.containers.lifecycle import remove_container, start_container


class RabbitMqFixture(ContainerFixture):
    name: ClassVar[str] = "rabbitmq"

    def __init__(self, image: str = "rabbitmq:3.13-alpine") -> None:
        super().__init__(image)
        self._container: RabbitMqContainer | None = None
        self._url: str | None = None

    @property
    def connection_string(self) -> str:
        if self._url is None:
            message = "The rabbitmq container is not started."
            raise RuntimeError(message)
        return self._url

    def environment(self) -> dict[str, str]:
        return {"RABBITMQ_CONNECTION_STRING": self.connection_string}

    async def reset(self) -> None:
        await asyncio.to_thread(self._purge_queues)

    def _purge_queues(self) -> None:
        container = self._container
        if container is None:
            return
        listing = container.exec(
            ["rabbitmqctl", "list_queues", "--quiet", "--no-table-headers", "name"]
        )
        if listing.exit_code != 0:
            message = f"rabbitmqctl list_queues failed: {listing.output!r}"
            raise RuntimeError(message)
        for line in listing.output.decode().splitlines():
            queue = line.strip()
            if queue:
                container.exec(["rabbitmqctl", "purge_queue", queue])

    def _start(self) -> None:
        container = RabbitMqContainer(self._image)
        # Register before starting so a failed start is still stopped by `ContainerFixture.start`.
        self._container = container
        start_container(container)
        host = container.get_container_host_ip()
        port = container.get_exposed_port(5672)
        self._url = f"amqp://guest:guest@{host}:{port}/"

    def _stop(self) -> None:
        if self._container is not None:
            remove_container(self._container)
            self._container = None
