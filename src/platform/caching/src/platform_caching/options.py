"""Caching settings, bindable from environment variables with ``__`` for nesting.

Examples: ``CACHE_EXPIRATION_MINUTES=10`` and ``CACHE_REDIS__CONNECTION_URL=redis://host:6379/0``.
"""

from datetime import timedelta

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from platform_abstractions.caching import DEFAULT_CACHE_PREFIX, CacheSerializationType


class RedisCacheOptions(BaseModel):
    connection_url: SecretStr | None = Field(
        default=None, description="Redis URL, for example redis://localhost:6379/0."
    )
    disable_health_checks: bool = Field(default=False, description="Skip the Redis health probe.")
    disable_tracing: bool = Field(default=False, description="Skip Redis span instrumentation.")


class CacheOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CACHE_", env_nested_delimiter="__")

    expiration_minutes: float = Field(
        default=30, gt=0, description="Default distributed (L2) entry lifetime."
    )
    local_expiration_minutes: float = Field(
        default=5, gt=0, description="Default in-memory (L1) entry lifetime."
    )
    maximum_payload_bytes: int = Field(
        default=1024 * 1024, gt=0, description="Larger serialized values are not stored."
    )
    maximum_key_length: int = Field(
        default=1024, gt=0, description="Longer keys bypass the cache entirely."
    )
    maximum_local_entries: int = Field(
        default=10_000, gt=0, description="L1 capacity; least recently used entries are evicted."
    )
    serialization_type: CacheSerializationType = Field(
        default=CacheSerializationType.JSON, description="Wire format of L2 values."
    )
    default_cache_prefix: str = Field(default=DEFAULT_CACHE_PREFIX, description="Key prefix.")
    redis: RedisCacheOptions = Field(default_factory=RedisCacheOptions)

    @property
    def expiration(self) -> timedelta:
        return timedelta(minutes=self.expiration_minutes)

    @property
    def local_expiration(self) -> timedelta:
        return timedelta(minutes=self.local_expiration_minutes)
