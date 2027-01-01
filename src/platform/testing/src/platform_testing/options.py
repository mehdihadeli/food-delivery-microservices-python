"""Settings of the test infrastructure (`TESTING_*` environment variables)."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from platform_testing.constants import DEFAULT_TIMEOUT_SECONDS


class TestingOptions(BaseSettings):
    """Container images, Docker policy and random seed for generated data."""

    __test__ = False  # not a test class, despite the name

    model_config = SettingsConfigDict(env_prefix="TESTING_", env_nested_delimiter="__")

    postgres_image: str = Field(default="postgres:17-alpine", description="PostgreSQL image.")
    mongo_image: str = Field(default="mongo:8", description="MongoDB image.")
    rabbitmq_image: str = Field(default="rabbitmq:3.13-alpine", description="RabbitMQ image.")
    redis_image: str = Field(default="redis:7-alpine", description="Redis image.")
    keycloak_image: str = Field(
        default="quay.io/keycloak/keycloak:26.4",
        description="Keycloak image; keep it aligned with the compose file.",
    )
    require_docker: bool = Field(
        default=False,
        description="Fail instead of skipping when Docker is unavailable (set it in CI).",
    )
    timeout_seconds: float = Field(
        default=DEFAULT_TIMEOUT_SECONDS,
        gt=0,
        description="Default wait for asynchronous effects.",
    )
    seed: int | None = Field(
        default=None, description="Seed for generated data; None gives a different run each time."
    )
