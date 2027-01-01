"""Tests for chat client, embedding client and chat option construction."""

from typing import Any

import pytest
from agent_framework.ollama import OllamaChatClient, OllamaEmbeddingClient
from agent_framework.openai import OpenAIChatCompletionClient, OpenAIEmbeddingClient

from platform_ai import AIConfigurationError, AIOptions, ModelOptions, ProviderType
from platform_ai_agent_framework import (
    create_chat_client,
    create_chat_options,
    create_embedding_client,
)


def should_create_ollama_client_when_provider_is_ollama(ollama_options: AIOptions) -> None:
    client: Any = create_chat_client(ollama_options)

    assert isinstance(client, OllamaChatClient)
    assert client.model == "qwen3:0.6b"


def should_create_openai_client_when_provider_is_openai() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OPENAI, model="gpt-4o", api_key="key")
    )

    client = create_chat_client(options)

    assert isinstance(client, OpenAIChatCompletionClient)


def should_create_azure_client_when_deployment_is_configured() -> None:
    options = AIOptions(
        chat=ModelOptions(
            provider=ProviderType.AZURE,
            endpoint="https://example.openai.azure.com",
            api_key="key",
            api_version="2024-06-01",
            deployment_name="gpt-deployment",
        )
    )

    client = create_chat_client(options)

    assert isinstance(client, OpenAIChatCompletionClient)


def should_require_api_version_when_provider_is_azure() -> None:
    options = AIOptions(
        chat=ModelOptions(
            provider=ProviderType.AZURE,
            endpoint="https://example.openai.azure.com",
            api_key="key",
            deployment_name="gpt",
        )
    )

    with pytest.raises(AIConfigurationError, match="api_version"):
        create_chat_client(options)


def should_require_model_when_chat_section_is_empty() -> None:
    with pytest.raises(AIConfigurationError):
        create_chat_client(AIOptions())


def should_use_ollama_token_limit_when_creating_chat_options(ollama_options: AIOptions) -> None:
    chat_options: dict[str, Any] = dict(create_chat_options(ollama_options))

    assert chat_options["temperature"] == 0.8
    assert chat_options["num_predict"] == 10_000
    assert chat_options["think"] is False
    assert chat_options["tool_choice"] == "auto"
    assert chat_options["allow_multiple_tool_calls"] is False
    assert "max_tokens" not in chat_options


def should_set_max_tokens_when_provider_is_openai() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OPENAI, model="gpt-4o", api_key="key"),
        temperature=0.2,
    )

    chat_options: dict[str, Any] = dict(create_chat_options(options))

    assert chat_options["max_tokens"] == 10_000
    assert chat_options["temperature"] == 0.2


def should_create_ollama_embedding_client_when_provider_is_ollama(
    ollama_options: AIOptions,
) -> None:
    client = create_embedding_client(ollama_options)

    assert isinstance(client, OllamaEmbeddingClient)


def should_create_openai_embedding_client_when_provider_is_openai() -> None:
    options = AIOptions(
        embedding=ModelOptions(
            provider=ProviderType.OPENAI, model="text-embedding-3-small", api_key="key"
        )
    )

    client = create_embedding_client(options)

    assert isinstance(client, OpenAIEmbeddingClient)


def should_fail_when_embedding_section_is_empty() -> None:
    with pytest.raises(AIConfigurationError):
        create_embedding_client(AIOptions())
