"""PostgreSQL connection, pooling, retry and migration settings."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

_ASYNC_DRIVER = "postgresql+asyncpg"
_PLAIN_SCHEMES = ("postgresql", "postgres")


class PostgresOptions(BaseSettings):
    """``POSTGRES_CONNECTION_STRING``, ``POSTGRES_POOL_SIZE`` ... (nested: ``POSTGRES_X__Y``)."""

    model_config = SettingsConfigDict(env_prefix="POSTGRES_", env_nested_delimiter="__")

    connection_string: SecretStr | None = Field(
        default=None,
        description="SQLAlchemy URL, e.g. postgresql://user:pass@host:5432/db. A plain "
        "postgresql:// or postgres:// URL is upgraded to the asyncpg driver.",
    )
    echo: bool = Field(default=False, description="Log every SQL statement.")
    pool_size: int = Field(default=10, ge=1)
    max_overflow: int = Field(default=20, ge=0)
    pool_timeout_seconds: float = Field(default=30, gt=0)
    pool_recycle_seconds: int = Field(default=1800, ge=-1)
    retry_attempts: int = Field(
        default=5, ge=1, description="Attempts for transient failures; 1 disables retrying."
    )
    retry_max_delay_seconds: float = Field(default=10, gt=0)
    alembic_config_file: str | None = Field(
        default=None, description="Path of alembic.ini used by the migration runner."
    )
    alembic_script_location: str | None = Field(
        default=None, description="Overrides `script_location` of the alembic configuration."
    )

    @property
    def async_url(self) -> str:
        """The connection string with an async driver.

        Raises:
            ValueError: When no connection string is configured.
        """
        if self.connection_string is None:
            message = "POSTGRES_CONNECTION_STRING is not configured."
            raise ValueError(message)
        url = make_url(self.connection_string.get_secret_value())
        if url.drivername in _PLAIN_SCHEMES:
            url = url.set(drivername=_ASYNC_DRIVER)
        return url.render_as_string(hide_password=False)
