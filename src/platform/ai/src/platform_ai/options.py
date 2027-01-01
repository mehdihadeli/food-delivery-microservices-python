"""Provider selection and model settings shared by every AI framework integration."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ProviderType(StrEnum):
    """Model providers supported by the framework integrations."""

    OLLAMA = "ollama"
    AZURE = "azure"
    OPENAI = "openai"


class AIConfigurationError(ValueError):
    """Raised when a model section is missing values required by its provider."""


class ModelOptions(BaseModel):
    """Connection settings for one model (chat or embedding)."""

    provider: ProviderType = Field(
        default=ProviderType.OLLAMA,
        description="Model provider used to reach the model.",
    )
    model: str | None = Field(default=None, description="Model name, for example `qwen3:0.6b`.")
    endpoint: str | None = Field(
        default=None,
        description="Provider endpoint. Required for Azure OpenAI; optional elsewhere.",
    )
    api_key: SecretStr | None = Field(
        default=None,
        description="API key. Required for Azure OpenAI and OpenAI.",
    )
    api_version: str | None = Field(default=None, description="Azure OpenAI API version.")
    deployment_name: str | None = Field(
        default=None,
        description="Azure OpenAI deployment name. Required for Azure OpenAI.",
    )

    def require_ready(self, *, role: str) -> None:
        """Check the section is complete for its provider.

        Mirrors the .NET building block: an endpoint or a model name is always required, Azure
        additionally needs an endpoint, API key and deployment, and OpenAI needs an API key.

        Args:
            role: Section label used in error messages, such as ``"chat"``.

        Raises:
            AIConfigurationError: When a required value is missing.
        """
        if not self.endpoint and not self.model:
            message = f"{role.capitalize()} endpoint or model is not configured."
            raise AIConfigurationError(message)

        missing: list[str] = []
        if self.provider is ProviderType.AZURE:
            if not self.endpoint:
                missing.append("endpoint")
            if not self.deployment_name:
                missing.append("deployment_name")
        if self.provider in {ProviderType.AZURE, ProviderType.OPENAI} and not (
            self.api_key and self.api_key.get_secret_value()
        ):
            missing.append("api_key")
        if missing:
            message = (
                f"{role.capitalize()} provider '{self.provider.value}' requires: "
                f"{', '.join(missing)}."
            )
            raise AIConfigurationError(message)


class AIOptions(BaseSettings):
    """Environment-driven AI settings.

    Environment variables use the ``AI_`` prefix and ``__`` for nesting, for example
    ``AI_CHAT__PROVIDER=azure`` or ``AI_CHAT_EXTENSION_DATA__think=false``.
    """

    model_config = SettingsConfigDict(
        env_prefix="AI_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    chat: ModelOptions = Field(default_factory=ModelOptions, description="Chat model settings.")
    embedding: ModelOptions = Field(
        default_factory=ModelOptions,
        description="Embedding model settings.",
    )
    temperature: float = Field(default=0.8, ge=0, le=2, description="Sampling temperature.")
    search_threshold: float | None = Field(
        default=None,
        description="Minimum similarity score for a search hit to be kept.",
    )
    maximum_invocation_count: int = Field(
        default=0,
        ge=0,
        description="Maximum tool invocations per agent run. Zero keeps the framework default.",
    )
    chat_extension_data: dict[str, Any] = Field(
        default_factory=dict,
        description="Provider-specific chat settings that override the built-in defaults.",
    )

    def resolve_search_threshold(self, threshold: float | None = None) -> float:
        """Return the explicit threshold or the configured default.

        Raises:
            AIConfigurationError: When neither value is set.
        """
        applied = threshold if threshold is not None else self.search_threshold
        if applied is None:
            message = "A search threshold must be passed or set through `search_threshold`."
            raise AIConfigurationError(message)
        return applied
