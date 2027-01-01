"""Redis container; reset flushes every database."""

from typing import ClassVar

from redis.asyncio import Redis
from testcontainers.community.redis import RedisContainer

from platform_testing.containers.base import ContainerFixture
from platform_testing.containers.lifecycle import remove_container, start_container


class RedisFixture(ContainerFixture):
    name: ClassVar[str] = "redis"

    def __init__(self, image: str = "redis:7-alpine") -> None:
        super().__init__(image)
        self._container: RedisContainer | None = None
        self._url: str | None = None

    @property
    def connection_string(self) -> str:
        if self._url is None:
            message = "The redis container is not started."
            raise RuntimeError(message)
        return self._url

    def environment(self) -> dict[str, str]:
        return {"CACHE_REDIS__CONNECTION_URL": self.connection_string}

    async def reset(self) -> None:
        client: Redis = Redis.from_url(self.connection_string)
        try:
            await client.flushall()
        finally:
            await client.aclose()

    def _start(self) -> None:
        container = RedisContainer(self._image)
        # Register before starting so a failed start is still stopped by `ContainerFixture.start`.
        self._container = container
        start_container(container)
        host = container.get_container_host_ip()
        port = container.get_exposed_port(6379)
        self._url = f"redis://{host}:{port}/0"

    def _stop(self) -> None:
        if self._container is not None:
            remove_container(self._container)
            self._container = None
