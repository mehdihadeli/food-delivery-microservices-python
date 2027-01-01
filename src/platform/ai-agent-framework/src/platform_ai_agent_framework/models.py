"""Builds Microsoft Agent Framework chat clients, embedding clients and options."""

from typing import Any, cast

from agent_framework import ChatOptions
from agent_framework.ollama import OllamaChatClient, OllamaEmbeddingClient
from agent_framework.openai import OpenAIChatCompletionClient, OpenAIEmbeddingClient

from platform_ai import (
    AIConfigurationError,
    AIOptions,
    ModelOptions,
    ProviderType,
    get_provider_chat_defaults,
)

DEFAULT_OLLAMA_ENDPOINT = "http://localhost:11434"

# Settings the chat options expose as first-class fields; the rest pass through unchanged.
_FIRST_CLASS_SETTINGS = frozenset({"temperature", "max_tokens"})


def _require(value: str | None, *, message: str) -> str:
    if not value:
        raise AIConfigurationError(message)
    return value


def _openai_kwargs(section: ModelOptions) -> dict[str, Any]:
    """Client arguments shared by the chat and embedding clients for OpenAI and Azure OpenAI."""
    api_key = section.api_key.get_secret_value() if section.api_key else None
    if section.provider is ProviderType.AZURE:
        return {
            "model": _require(
                section.deployment_name, message="Azure OpenAI requires a `deployment_name`."
            ),
            "api_key": api_key,
            "azure_endpoint": _require(
                section.endpoint, message="Azure OpenAI requires an `endpoint`."
            ),
            "api_version": _require(
                section.api_version, message="Azure OpenAI requires `api_version`."
            ),
        }
    return {
        "model": _require(section.model, message="OpenAI requires a `model`."),
        "api_key": api_key,
        "base_url": section.endpoint,
    }


def create_chat_client(options: AIOptions) -> OpenAIChatCompletionClient | OllamaChatClient:
    """Create the chat client for the configured provider.

    Raises:
        AIConfigurationError: When the chat section is incomplete.
    """
    options.chat.require_ready(role="chat")
    section = options.chat
    if section.provider is ProviderType.OLLAMA:
        return OllamaChatClient(
            host=section.endpoint or DEFAULT_OLLAMA_ENDPOINT,
            model=_require(section.model, message="Ollama requires a `model`."),
        )
    return OpenAIChatCompletionClient(**_openai_kwargs(section))


def create_chat_options(options: AIOptions) -> ChatOptions[Any]:
    """Translate the provider chat defaults into default options for an agent.

    Ollama takes its token limit from ``num_predict``, which the defaults already carry.
    """
    defaults = get_provider_chat_defaults(options)
    chat_options: dict[str, Any] = {
        "temperature": defaults.temperature,
        "tool_choice": defaults.tool_choice,
        "allow_multiple_tool_calls": defaults.allow_multiple_tool_calls,
        **{
            key: value
            for key, value in defaults.additional_properties.items()
            if key not in _FIRST_CLASS_SETTINGS
        },
    }
    if options.chat.provider is not ProviderType.OLLAMA:
        chat_options["max_tokens"] = defaults.max_output_tokens
    return cast("ChatOptions[Any]", chat_options)


def create_embedding_client(options: AIOptions) -> OpenAIEmbeddingClient | OllamaEmbeddingClient:
    """Create the embedding client for the configured provider.

    Raises:
        AIConfigurationError: When the embedding section is incomplete.
    """
    options.embedding.require_ready(role="embedding")
    section = options.embedding
    if section.provider is ProviderType.OLLAMA:
        return OllamaEmbeddingClient(
            host=section.endpoint or DEFAULT_OLLAMA_ENDPOINT,
            model=_require(section.model, message="Ollama requires a `model`."),
        )
    return OpenAIEmbeddingClient(**_openai_kwargs(section))
