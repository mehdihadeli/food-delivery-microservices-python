import asyncio

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from typer.testing import CliRunner

from catalogs.cli import app
from catalogs.settings import CatalogsSettings
from catalogs.shared.data.catalog_db_context import messaging_schema
from platform_persistence_postgres import build_alembic_config
from platform_persistence_postgres.alembic_env import CONNECTION_ATTRIBUTE
from platform_testing.containers import PostgresFixture


async def _catalog_tables(connection_string: str) -> set[str]:
    engine = create_async_engine(connection_string)
    try:
        async with engine.connect() as connection:
            tables = await connection.run_sync(
                lambda sync: inspect(sync).get_table_names(schema="catalog")
            )
            return set(tables)
    finally:
        await engine.dispose()


async def _downgrade(connection_string: str) -> None:
    engine = create_async_engine(connection_string)
    config = build_alembic_config(CatalogsSettings().postgres_options())

    def downgrade(connection: Connection) -> None:
        config.attributes[CONNECTION_ATTRIBUTE] = connection
        command.downgrade(config, "base")

    try:
        async with engine.begin() as connection:
            await connection.run_sync(downgrade)
    finally:
        await engine.dispose()


async def _verify_migration_matches_metadata(connection_string: str) -> None:
    engine = create_async_engine(connection_string)

    def verify(connection: Connection) -> None:
        tables = set(inspect(connection).get_table_names())
        assert {"inbox", "outbox", "outbox_dlq"} <= tables
        context = MigrationContext.configure(connection, opts={"include_schemas": True})
        assert compare_metadata(context, messaging_schema().metadata) == []

    try:
        async with engine.connect() as connection:
            await connection.run_sync(verify)
    finally:
        await engine.dispose()


def should_upgrade_and_downgrade_when_migrations_are_run(
    postgres_container: PostgresFixture,
) -> None:
    runner = CliRunner()
    environment = postgres_container.environment()

    before = runner.invoke(app, ["migrate", "--check"], env=environment)
    assert before.exit_code == 1

    upgraded = runner.invoke(app, ["migrate"], env=environment)
    assert upgraded.exit_code == 0, upgraded.output
    assert runner.invoke(app, ["migrate", "--check"], env=environment).exit_code == 0
    assert asyncio.run(_catalog_tables(postgres_container.connection_string)) == {
        "brands",
        "categories",
        "suppliers",
        "products",
        "product_images",
        "product_views",
    }
    asyncio.run(_verify_migration_matches_metadata(postgres_container.connection_string))

    asyncio.run(_downgrade(postgres_container.connection_string))
    assert runner.invoke(app, ["migrate", "--check"], env=environment).exit_code == 1
