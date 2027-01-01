"""Application settings read from `CATALOGS_*` environment variables."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from catalogs.shared.data import migrations
from platform_persistence_postgres import PostgresOptions
from platform_web import current_environment

MIGRATIONS_DIRECTORY = Path(migrations.__file__).parent
"""Alembic script location; shipped inside the package so it works in a built wheel."""


class CatalogsSettings(BaseSettings):
    """Service-level settings; infrastructure settings live in the platform option classes.

    PostgreSQL, RabbitMQ, Redis, Keycloak and telemetry settings are read by their own option
    classes (`POSTGRES_*`, `RABBITMQ_*`, `CACHE_*`, `KEYCLOAK_*`, `TELEMETRY_*`).
    """

    model_config = SettingsConfigDict(env_prefix="CATALOGS_", env_nested_delimiter="__")

    environment: str = Field(
        default_factory=current_environment,
        description="Deployment environment name. Defaults to `APP_ENVIRONMENT`, else Production.",
    )
    worker_id: int = Field(
        default=0,
        ge=0,
        le=1023,
        description="Snowflake worker id; every running instance needs a distinct value.",
    )
    migrate_on_startup: bool = Field(
        default=False,
        description="Apply pending database migrations before the API starts serving.",
    )

    def postgres_options(self) -> PostgresOptions:
        """PostgreSQL options (`POSTGRES_*`) pointing at the Catalogs migrations."""
        return PostgresOptions(alembic_script_location=str(MIGRATIONS_DIRECTORY))
