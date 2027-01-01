"""MongoDB container; reset drops every collection of the test database."""

from typing import ClassVar

from pymongo import AsyncMongoClient
from testcontainers.community.mongodb import MongoDbContainer

from platform_testing.containers.base import ContainerFixture
from platform_testing.containers.lifecycle import remove_container, start_container


class MongoFixture(ContainerFixture):
    name: ClassVar[str] = "mongo"

    def __init__(self, image: str = "mongo:8", *, database_name: str = "test") -> None:
        super().__init__(image)
        self._database_name = database_name
        self._container: MongoDbContainer | None = None
        self._url: str | None = None

    @property
    def database_name(self) -> str:
        return self._database_name

    @property
    def connection_string(self) -> str:
        if self._url is None:
            message = "The mongo container is not started."
            raise RuntimeError(message)
        return self._url

    def environment(self) -> dict[str, str]:
        return {
            "MONGO_CONNECTION_STRING": self.connection_string,
            "MONGO_DATABASE_NAME": self._database_name,
        }

    async def reset(self) -> None:
        client: AsyncMongoClient = AsyncMongoClient(self.connection_string)
        try:
            database = client[self._database_name]
            for collection in await database.list_collection_names():
                await database.drop_collection(collection)
        finally:
            await client.close()

    def _start(self) -> None:
        container = MongoDbContainer(self._image)
        # Register before starting so a failed start is still stopped by `ContainerFixture.start`.
        self._container = container
        start_container(container)
        self._url = container.get_connection_url()

    def _stop(self) -> None:
        if self._container is not None:
            remove_container(self._container)
            self._container = None
