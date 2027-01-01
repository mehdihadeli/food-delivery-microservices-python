"""Applies database migrations and seeds data on startup."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from logging import getLogger

from alembic import command
from alembic.config import Config
from opentelemetry import trace
from opentelemetry.trace import Span
from sqlalchemy import MetaData
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from platform_abstractions.persistence import DataSeeder
from platform_core.diagnostics import ActivityRunner
from platform_persistence_postgres.alembic_env import CONNECTION_ATTRIBUTE
from platform_persistence_postgres.options import PostgresOptions

logger = getLogger(__name__)

MIGRATIONS_TRACER_NAME = "DbMigrations"
"""Name of the tracer; add it to the telemetry sources so migration spans are exported."""


def build_alembic_config(options: PostgresOptions) -> Config:
    """Builds the Alembic configuration from `alembic_config_file` / `alembic_script_location`.

    Raises:
        ValueError: When neither setting is configured.
    """
    if options.alembic_config_file is None and options.alembic_script_location is None:
        message = "Set POSTGRES_ALEMBIC_CONFIG_FILE or POSTGRES_ALEMBIC_SCRIPT_LOCATION."
        raise ValueError(message)
    config = Config(options.alembic_config_file)
    if options.alembic_script_location is not None:
        config.set_main_option("script_location", options.alembic_script_location)
    return config


class DatabaseMigrator:
    """Migrates the schema, then runs the seeder: the `MigrationSeedWorker` counterpart.

    With an Alembic configuration the schema is upgraded to `head`. Without one, the tables of
    `metadata` are created when missing; that never alters existing tables, so use Alembic
    for anything beyond a first deployment.

    Args:
        engine: Engine of the database to migrate.
        alembic_config: Alembic configuration whose `env.py` uses `run_migrations_online`.
        metadata: Schema created when no Alembic configuration is given.
        seeder: Seeds data after the schema is ready.
        runner: Span runner; defaults to the `DbMigrations` tracer.
    """

    def __init__(
        self,
        engine: AsyncEngine,
        *,
        alembic_config: Config | None = None,
        metadata: MetaData | None = None,
        seeder: DataSeeder | None = None,
        runner: ActivityRunner | None = None,
    ) -> None:
        if alembic_config is None and metadata is None:
            message = "Provide an Alembic configuration or the metadata to create."
            raise ValueError(message)
        self._engine = engine
        self._alembic_config = alembic_config
        self._metadata = metadata
        self._seeder = seeder
        self._runner = runner or ActivityRunner(trace.get_tracer(MIGRATIONS_TRACER_NAME))

    async def run(self) -> None:
        """Migrates and seeds inside one `DbMigrations` span."""

        async def work(_span: Span) -> None:
            await self.migrate()
            await self.seed()

        await self._runner.execute("DbMigrations.run", work)

    async def migrate(self) -> None:
        logger.info("Migrating the database")
        async with self._engine.begin() as connection:
            await connection.run_sync(self._migrate_sync)
        logger.info("Database migration finished")

    async def seed(self) -> None:
        if self._seeder is None:
            return
        logger.info("Seeding the database")
        await self._seeder.seed_all()

    def _migrate_sync(self, connection: Connection) -> None:
        if self._alembic_config is not None:
            self._alembic_config.attributes[CONNECTION_ATTRIBUTE] = connection
            try:
                command.upgrade(self._alembic_config, "head")
            finally:
                self._alembic_config.attributes.pop(CONNECTION_ATTRIBUTE, None)
        elif self._metadata is not None:
            self._metadata.create_all(connection)


@asynccontextmanager
async def migration_lifespan(migrator: DatabaseMigrator) -> AsyncGenerator[None]:
    """FastAPI lifespan fragment that migrates and seeds before the app serves requests.

    Combine it with other lifespans using `async with migration_lifespan(migrator): yield`.
    """
    await migrator.run()
    yield
