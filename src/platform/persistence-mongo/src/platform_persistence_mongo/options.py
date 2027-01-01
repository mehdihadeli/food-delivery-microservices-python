"""MongoDB connection settings."""

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class MongoOptions(BaseSettings):
    """``MONGO_CONNECTION_STRING``, ``MONGO_DATABASE_NAME`` ... (nested: ``MONGO_X__Y``)."""

    model_config = SettingsConfigDict(env_prefix="MONGO_", env_nested_delimiter="__")

    connection_string: SecretStr | None = Field(
        default=None,
        description="MongoDB URI, e.g. mongodb://user:pass@host:27017/appdb?replicaSet=rs0. "
        "Multi-document transactions need a replica set or a sharded cluster.",
    )
    database_name: str | None = Field(
        default=None,
        description="Database to use. Falls back to the database named in the connection string.",
    )
    uuid_representation: Literal[
        "standard", "pythonLegacy", "javaLegacy", "csharpLegacy", "unspecified"
    ] = Field(
        default="standard",
        description="How UUID values are stored. Use `standard` unless reading legacy data.",
    )
    max_pool_size: int = Field(default=100, ge=1, description="Connections kept per server.")
    server_selection_timeout_ms: int = Field(
        default=30_000, ge=1, description="How long a request waits for a usable server."
    )
