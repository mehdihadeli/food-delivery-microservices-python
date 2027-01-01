"""Database registration, migration on startup and its health check."""

from dishka import AsyncContainer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from platform_health_check import CallableCheck, HealthCheckService
from platform_persistence_postgres import (
    DatabaseMigrator,
    PostgresOptions,
    PostgresProvider,
    build_alembic_config,
)
from platform_web import ApplicationBuilder


def add_storage(builder: ApplicationBuilder, options: PostgresOptions) -> None:
    builder.add_providers(PostgresProvider(options=options))


async def migrate_database(container: AsyncContainer, options: PostgresOptions) -> None:
    engine = await container.get(AsyncEngine)
    migrator = DatabaseMigrator(engine, alembic_config=build_alembic_config(options))
    await migrator.migrate()


def register_storage_health(health: HealthCheckService, container: AsyncContainer) -> None:
    async def database_ready() -> bool:
        engine = await container.get(AsyncEngine)
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True

    health.register(CallableCheck("postgres", database_ready))
