"""PostgreSQL container with a Respawn-style reset (TRUNCATE every table)."""

from collections.abc import Iterable
from typing import ClassVar

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.community.postgres import PostgresContainer

from platform_testing.containers.base import ContainerFixture
from platform_testing.containers.lifecycle import remove_container, start_container


class PostgresFixture(ContainerFixture):
    """PostgreSQL reachable through asyncpg (`postgresql+asyncpg://...`)."""

    name: ClassVar[str] = "postgres"

    def __init__(
        self, image: str = "postgres:17-alpine", *, preserved_tables: Iterable[str] = ()
    ) -> None:
        super().__init__(image)
        self._preserved = frozenset({"alembic_version", *preserved_tables})
        self._container: PostgresContainer | None = None
        self._url: str | None = None

    @property
    def connection_string(self) -> str:
        if self._url is None:
            message = "The postgres container is not started."
            raise RuntimeError(message)
        return self._url

    def environment(self) -> dict[str, str]:
        return {"POSTGRES_CONNECTION_STRING": self.connection_string}

    async def reset(self) -> None:
        """Truncates all tables except the preserved ones (migration history by default)."""
        engine = create_async_engine(self.connection_string, poolclass=NullPool)
        try:
            async with engine.begin() as connection:
                result = await connection.execute(
                    text(
                        "SELECT schemaname, tablename FROM pg_tables "
                        "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
                    )
                )
                quote = engine.dialect.identifier_preparer.quote
                names = [
                    f"{quote(schema)}.{quote(table)}"
                    for schema, table in result.all()
                    if table not in self._preserved
                ]
                if names:
                    # Identifiers come from the catalogue and are quoted; nothing is user input.
                    statement = f"TRUNCATE TABLE {', '.join(names)} RESTART IDENTITY CASCADE"
                    await connection.execute(text(statement))
        finally:
            await engine.dispose()

    def _start(self) -> None:
        container = PostgresContainer(self._image, driver="asyncpg")
        # Register before starting so a failed start is still stopped by `ContainerFixture.start`.
        self._container = container
        start_container(container)
        self._url = container.get_connection_url()

    def _stop(self) -> None:
        if self._container is not None:
            remove_container(self._container)
            self._container = None
