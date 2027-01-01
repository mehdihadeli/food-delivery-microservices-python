"""Helper for Alembic's `env.py` that works with the platform's async engine.

An `env.py` for a service is two lines:

    from alembic import context
    from platform_persistence_postgres.alembic_env import run_migrations_online

    run_migrations_online(context.config, target_metadata=Base.metadata)

The migration runner hands Alembic an open connection through `config.attributes["connection"]`.
Running `alembic upgrade head` from the command line has no such connection, so the helper
then builds an engine from `sqlalchemy.url` (or the `POSTGRES_CONNECTION_STRING` setting).
"""

import asyncio
from logging import getLogger

from alembic import context
from alembic.config import Config
from sqlalchemy import MetaData
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from platform_persistence_postgres.options import PostgresOptions

logger = getLogger(__name__)

CONNECTION_ATTRIBUTE = "connection"


def _migrate(connection: Connection, target_metadata: MetaData | None) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        # SQLite cannot ALTER most things in place.
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


async def _migrate_with_new_engine(config: Config, target_metadata: MetaData | None) -> None:
    url = config.get_main_option("sqlalchemy.url") or PostgresOptions().async_url
    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_migrate, target_metadata)
            await connection.commit()
    finally:
        await engine.dispose()


def run_migrations_online(config: Config, *, target_metadata: MetaData | None) -> None:
    """Runs the migrations on the connection supplied by the runner, or on a new engine."""
    connection: Connection | None = config.attributes.get(CONNECTION_ATTRIBUTE)
    if connection is not None:
        _migrate(connection, target_metadata)
        return
    asyncio.run(_migrate_with_new_engine(config, target_metadata))
