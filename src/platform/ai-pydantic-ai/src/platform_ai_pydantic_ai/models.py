"""Builds Pydantic AI chat models, embedders and settings from ``AIOptions``."""

from typing import Any

from pydantic_ai.embeddings import Embedder as PydanticEmbedder
from pydantic_ai.embeddings.openai import OpenAIEmbeddingModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers import Provider
from pydantic_ai.providers.azure import AzureProvider
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from platform_ai import (
    AIConfigurationError,
    AIOptions,
    ModelOptions,
    ProviderType,
    get_provider_chat_defaults,
)

# Settings that Pydantic AI exposes as first-class fields rather than provider extras.
_FIRST_CLASS_SETTINGS = frozenset({"temperature", "max_tokens"})


DEFAULT_OLLAMA_ENDPOINT = "http://localhost:11434"


def _ollama_base_url(endpoint: str | None) -> str:
    """Ollama serves its OpenAI-compatible API below ``/v1``; default to a local daemon."""
    base = (endpoint or DEFAULT_OLLAMA_ENDPOINT).rstrip("/")
    return base if base.endswith("/v1") else f"{base}/v1"


def _model_name(section: ModelOptions) -> str:
    name = section.deployment_name if section.provider is ProviderType.AZURE else section.model
    if not name:
        message = f"A model name is required for provider '{section.provider.value}'."
        raise AIConfigurationError(message)
    return name


def create_provider(section: ModelOptions) -> Provider[Any]:
    """Create the OpenAI-compatible provider that matches ``section.provider``."""
    api_key = section.api_key.get_secret_value() if section.api_key else None
    match section.provider:
        case ProviderType.OLLAMA:
            return OllamaProvider(base_url=_ollama_base_url(section.endpoint), api_key=api_key)
        case ProviderType.AZURE:
            if not section.api_version:
                message = "Azure OpenAI requires `api_version` with Pydantic AI."
                raise AIConfigurationError(message)
            return AzureProvider(
                azure_endpoint=section.endpoint,
                api_version=section.api_version,
                api_key=api_key,
            )
        case ProviderType.OPENAI:
            return OpenAIProvider(base_url=section.endpoint, api_key=api_key)


def create_model_settings(options: AIOptions) -> ModelSettings:
    """Translate the provider chat defaults into Pydantic AI model settings."""
    defaults = get_provider_chat_defaults(options)
    extras = {
        key: value
        for key, value in defaults.additional_properties.items()
        if key not in _FIRST_CLASS_SETTINGS
    }
    settings = ModelSettings(
        temperature=defaults.temperature,
        max_tokens=defaults.max_output_tokens,
        tool_choice=defaults.tool_choice,
        parallel_tool_calls=defaults.allow_multiple_tool_calls,
    )
    if extras:
        settings["extra_body"] = extras
    return settings


def create_chat_model(options: AIOptions) -> OpenAIChatModel:
    """Create the chat model for the configured provider.

    Raises:
        AIConfigurationError: When the chat section is incomplete.
    """
    options.chat.require_ready(role="chat")
    return OpenAIChatModel(
        _model_name(options.chat),
        provider=create_provider(options.chat),
        settings=create_model_settings(options),
    )


def create_embedder(options: AIOptions) -> PydanticEmbedder:
    """Create the embedder for the configured provider.

    Raises:
        AIConfigurationError: When the embedding section is incomplete.
    """
    options.embedding.require_ready(role="embedding")
    return PydanticEmbedder(
        OpenAIEmbeddingModel(
            _model_name(options.embedding),
            provider=create_provider(options.embedding),
        )
    )
