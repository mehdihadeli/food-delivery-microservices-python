"""Builds LangChain chat models and embeddings from ``AIOptions``."""

from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_openai import (
    AzureChatOpenAI,
    AzureOpenAIEmbeddings,
    ChatOpenAI,
    OpenAIEmbeddings,
)
from pydantic import SecretStr

from platform_ai import (
    AIConfigurationError,
    AIOptions,
    ModelOptions,
    ProviderType,
    get_provider_chat_defaults,
)

DEFAULT_OLLAMA_ENDPOINT = "http://localhost:11434"

# Settings LangChain exposes as first-class fields rather than provider extras.
_FIRST_CLASS_SETTINGS = frozenset({"temperature", "max_tokens"})


def _require(value: str | None, *, message: str) -> str:
    if not value:
        raise AIConfigurationError(message)
    return value


def _azure_settings(section: ModelOptions) -> tuple[str, str, str]:
    """Return ``(deployment, endpoint, api_version)`` for an Azure section."""
    deployment = _require(
        section.deployment_name, message="Azure OpenAI requires a `deployment_name`."
    )
    endpoint = _require(section.endpoint, message="Azure OpenAI requires an `endpoint`.")
    api_version = _require(section.api_version, message="Azure OpenAI requires `api_version`.")
    return deployment, endpoint, api_version


def _api_key(section: ModelOptions) -> SecretStr | None:
    return section.api_key


def create_chat_model(options: AIOptions) -> BaseChatModel:
    """Create the chat model for the configured provider.

    Provider defaults (temperature, token limit, extra properties) are applied to the model.

    Raises:
        AIConfigurationError: When the chat section is incomplete.
    """
    options.chat.require_ready(role="chat")
    section = options.chat
    defaults = get_provider_chat_defaults(options)
    extras: dict[str, Any] = {
        key: value
        for key, value in defaults.additional_properties.items()
        if key not in _FIRST_CLASS_SETTINGS
    }
    match section.provider:
        case ProviderType.OLLAMA:
            model = _require(section.model, message="Ollama requires a `model`.")
            reasoning = extras.get("think")
            return ChatOllama(
                model=model,
                base_url=section.endpoint or DEFAULT_OLLAMA_ENDPOINT,
                temperature=defaults.temperature,
                num_predict=defaults.max_output_tokens,
                reasoning=reasoning if isinstance(reasoning, bool) else None,
            )
        case ProviderType.AZURE:
            deployment, endpoint, api_version = _azure_settings(section)
            return AzureChatOpenAI(
                azure_deployment=deployment,
                azure_endpoint=endpoint,
                api_version=api_version,
                api_key=_api_key(section),
                temperature=defaults.temperature,
                max_tokens=defaults.max_output_tokens,
                extra_body=extras or None,
            )
        case ProviderType.OPENAI:
            model = _require(section.model, message="OpenAI requires a `model`.")
            return ChatOpenAI(
                model=model,
                base_url=section.endpoint,
                api_key=_api_key(section),
                temperature=defaults.temperature,
                max_tokens=defaults.max_output_tokens,
                extra_body=extras or None,
            )


def create_embeddings(options: AIOptions) -> Embeddings:
    """Create the embedding model for the configured provider.

    Raises:
        AIConfigurationError: When the embedding section is incomplete.
    """
    options.embedding.require_ready(role="embedding")
    section = options.embedding
    match section.provider:
        case ProviderType.OLLAMA:
            model = _require(section.model, message="Ollama requires a `model`.")
            return OllamaEmbeddings(
                model=model,
                base_url=section.endpoint or DEFAULT_OLLAMA_ENDPOINT,
            )
        case ProviderType.AZURE:
            deployment, endpoint, api_version = _azure_settings(section)
            return AzureOpenAIEmbeddings(
                azure_deployment=deployment,
                azure_endpoint=endpoint,
                api_version=api_version,
                api_key=_api_key(section),
            )
        case ProviderType.OPENAI:
            model = _require(section.model, message="OpenAI requires a `model`.")
            return OpenAIEmbeddings(
                model=model,
                base_url=section.endpoint,
                api_key=_api_key(section),
            )
