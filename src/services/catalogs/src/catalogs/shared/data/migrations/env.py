"""Alembic environment: runs on the connection the migrator supplies, or on a new engine."""

from alembic import context

from catalogs.shared.data.catalog_db_context import messaging_schema
from platform_persistence_postgres.alembic_env import run_migrations_online

target_metadata = messaging_schema().metadata

run_migrations_online(context.config, target_metadata=target_metadata)
