import sqlite3
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from alembic import command
from alembic.config import Config
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from sqlalchemy import Column, Integer, MetaData, Table
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from platform_abstractions.persistence import DataSeeder
from platform_core.diagnostics import ActivityRunner
from platform_persistence_postgres.migrations import (
    DatabaseMigrator,
    build_alembic_config,
    migration_lifespan,
)
from platform_persistence_postgres.options import PostgresOptions

ENV_PY = """
from alembic import context

from platform_persistence_postgres.alembic_env import run_migrations_online

run_migrations_online(context.config, target_metadata=None)
"""

REVISION_PY = """
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table("widget", sa.Column("id", sa.Integer, primary_key=True))


def downgrade() -> None:
    op.drop_table("widget")
"""


@pytest.fixture
def script_location(tmp_path: Path) -> Path:
    location = tmp_path / "migrations"
    (location / "versions").mkdir(parents=True)
    (location / "env.py").write_text(ENV_PY)
    (location / "versions" / "0001_create_widget.py").write_text(REVISION_PY)
    return location


def _tables(database: Path) -> set[str]:
    with sqlite3.connect(database) as connection:
        rows = connection.execute("select name from sqlite_master where type = 'table'")
        return {row[0] for row in rows}


def _metadata() -> MetaData:
    metadata = MetaData()
    Table("gadget", metadata, Column("id", Integer, primary_key=True))
    return metadata


@pytest.fixture
def database_file(tmp_path: Path) -> Path:
    return tmp_path / "migrated.db"


@pytest.fixture
def migration_engine(database_file: Path) -> AsyncEngine:
    return create_async_engine(f"sqlite+aiosqlite:///{database_file}")


def should_raise_when_no_alembic_setting_is_configured() -> None:
    with pytest.raises(ValueError, match="ALEMBIC"):
        build_alembic_config(PostgresOptions())


def should_use_script_location_when_it_is_configured(script_location: Path) -> None:
    config = build_alembic_config(PostgresOptions(alembic_script_location=str(script_location)))

    assert config.get_main_option("script_location") == str(script_location)


def should_override_script_location_when_config_file_and_location_are_set(
    tmp_path: Path, script_location: Path
) -> None:
    ini = tmp_path / "alembic.ini"
    ini.write_text("[alembic]\nscript_location = somewhere/else\n")

    config = build_alembic_config(
        PostgresOptions(alembic_config_file=str(ini), alembic_script_location=str(script_location))
    )

    assert config.get_main_option("script_location") == str(script_location)


def should_read_script_location_from_file_when_only_config_file_is_set(tmp_path: Path) -> None:
    ini = tmp_path / "alembic.ini"
    ini.write_text("[alembic]\nscript_location = somewhere/else\n")

    config = build_alembic_config(PostgresOptions(alembic_config_file=str(ini)))

    assert config.get_main_option("script_location") == "somewhere/else"


def should_reject_migrator_when_neither_alembic_nor_metadata_is_given(
    migration_engine: AsyncEngine,
) -> None:
    with pytest.raises(ValueError, match="Alembic"):
        DatabaseMigrator(migration_engine)


async def should_upgrade_to_head_and_seed_when_alembic_is_configured(
    migration_engine: AsyncEngine, script_location: Path, database_file: Path
) -> None:
    seeder = AsyncMock(spec=DataSeeder)
    config = build_alembic_config(PostgresOptions(alembic_script_location=str(script_location)))
    migrator = DatabaseMigrator(migration_engine, alembic_config=config, seeder=seeder)

    await migrator.run()
    await migrator.run()

    assert "widget" in _tables(database_file)
    assert "alembic_version" in _tables(database_file)
    assert seeder.seed_all.await_count == 2
    assert "connection" not in config.attributes
    await migration_engine.dispose()


async def should_create_tables_from_metadata_when_alembic_is_not_configured(
    migration_engine: AsyncEngine, database_file: Path
) -> None:
    await DatabaseMigrator(migration_engine, metadata=_metadata()).run()

    assert "gadget" in _tables(database_file)
    await migration_engine.dispose()


async def should_record_span_when_migration_runs(migration_engine: AsyncEngine) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    migrator = DatabaseMigrator(
        migration_engine,
        metadata=_metadata(),
        runner=ActivityRunner(provider.get_tracer("test")),
    )

    await migrator.run()

    spans = exporter.get_finished_spans()
    assert [span.name for span in spans] == ["DbMigrations.run"]
    assert spans[0].status.status_code is not StatusCode.ERROR
    await migration_engine.dispose()


async def should_mark_span_failed_when_seeding_raises(migration_engine: AsyncEngine) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    seeder = AsyncMock(spec=DataSeeder)
    seeder.seed_all.side_effect = RuntimeError("seed failed")
    migrator = DatabaseMigrator(
        migration_engine,
        metadata=_metadata(),
        seeder=seeder,
        runner=ActivityRunner(provider.get_tracer("test")),
    )

    with pytest.raises(RuntimeError, match="seed failed"):
        await migrator.run()

    assert exporter.get_finished_spans()[0].status.status_code is StatusCode.ERROR
    await migration_engine.dispose()


async def should_migrate_before_serving_when_using_lifespan(
    migration_engine: AsyncEngine, database_file: Path
) -> None:
    migrator = DatabaseMigrator(migration_engine, metadata=_metadata())

    async with migration_lifespan(migrator):
        assert "gadget" in _tables(database_file)

    await migration_engine.dispose()


def should_build_own_engine_when_running_alembic_from_the_command_line(
    script_location: Path, database_file: Path
) -> None:
    config = Config()
    config.set_main_option("script_location", str(script_location))
    config.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{database_file}")

    command.upgrade(config, "head")

    assert "widget" in _tables(database_file)
