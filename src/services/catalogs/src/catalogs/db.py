"""Database upgrade and up-to-date check used by the CLI and the application lifespan."""

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Connection

from platform_persistence_postgres import (
    DatabaseMigrator,
    PostgresOptions,
    build_alembic_config,
    create_engine,
)


def _current_revision(connection: Connection) -> str | None:
    return MigrationContext.configure(connection).get_current_revision()


def head_revision(config: Config) -> str | None:
    """The newest revision shipped with the service."""
    return ScriptDirectory.from_config(config).get_current_head()


async def upgrade_database(options: PostgresOptions) -> None:
    """Applies every pending migration."""
    engine = create_engine(options)
    try:
        migrator = DatabaseMigrator(engine, alembic_config=build_alembic_config(options))
        await migrator.migrate()
    finally:
        await engine.dispose()


async def is_database_up_to_date(options: PostgresOptions) -> bool:
    """True when the database is at the newest revision."""
    engine = create_engine(options)
    try:
        async with engine.connect() as connection:
            current = await connection.run_sync(_current_revision)
    finally:
        await engine.dispose()
    return current == head_revision(build_alembic_config(options))
