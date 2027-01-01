"""Tests for chat model and embedding construction."""

from typing import Any

import pytest
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_openai import (
    AzureChatOpenAI,
    AzureOpenAIEmbeddings,
    ChatOpenAI,
    OpenAIEmbeddings,
)

from platform_ai import AIConfigurationError, AIOptions, ModelOptions, ProviderType
from platform_ai_langgraph import create_chat_model, create_embeddings


def should_use_local_endpoint_when_provider_is_ollama(ollama_options: AIOptions) -> None:
    model: Any = create_chat_model(ollama_options)

    assert isinstance(model, ChatOllama)
    assert model.model == "qwen3:0.6b"
    assert model.base_url == "http://localhost:11434"
    assert model.temperature == 0.8
    assert model.num_predict == 10_000
    assert model.reasoning is False


def should_use_configured_endpoint_when_ollama_endpoint_is_given() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OLLAMA, model="m", endpoint="http://ollama:11434")
    )

    model: Any = create_chat_model(options)

    assert model.base_url == "http://ollama:11434"


def should_use_deployment_when_provider_is_azure() -> None:
    options = AIOptions(
        chat=ModelOptions(
            provider=ProviderType.AZURE,
            endpoint="https://example.openai.azure.com",
            api_key="key",
            api_version="2024-06-01",
            deployment_name="gpt-deployment",
        )
    )

    model: Any = create_chat_model(options)

    assert isinstance(model, AzureChatOpenAI)
    assert model.deployment_name == "gpt-deployment"
    assert model.azure_endpoint == "https://example.openai.azure.com"
    assert model.openai_api_version == "2024-06-01"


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
        create_chat_model(options)


def should_use_openai_endpoint_when_provider_is_openai() -> None:
    options = AIOptions(
        chat=ModelOptions(
            provider=ProviderType.OPENAI, model="gpt-4o", api_key="key", endpoint="https://gw/v1"
        )
    )

    model: Any = create_chat_model(options)

    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "gpt-4o"
    assert model.openai_api_base == "https://gw/v1"
    assert model.max_tokens == 10_000


def should_pass_user_extension_data_as_extra_body_when_provider_is_openai() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OPENAI, model="m", api_key="k"),
        chat_extension_data={"seed": 7},
    )

    model: Any = create_chat_model(options)

    assert model.extra_body["seed"] == 7


def should_apply_think_extension_when_provider_is_ollama() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OLLAMA, model="m"),
        chat_extension_data={"think": True},
    )

    model: Any = create_chat_model(options)

    assert model.reasoning is True


def should_fail_before_building_model_when_chat_section_is_incomplete() -> None:
    with pytest.raises(AIConfigurationError):
        create_chat_model(AIOptions())


def should_fail_when_embedding_section_is_not_configured() -> None:
    with pytest.raises(AIConfigurationError):
        create_embeddings(AIOptions())


def should_build_ollama_embeddings_when_provider_is_ollama(ollama_options: AIOptions) -> None:
    embeddings: Any = create_embeddings(ollama_options)

    assert isinstance(embeddings, OllamaEmbeddings)
    assert embeddings.model == "all-minilm"
    assert embeddings.base_url == "http://localhost:11434"


def should_build_azure_embeddings_when_provider_is_azure() -> None:
    options = AIOptions(
        embedding=ModelOptions(
            provider=ProviderType.AZURE,
            endpoint="https://example.openai.azure.com",
            api_key="key",
            api_version="2024-06-01",
            deployment_name="emb",
        )
    )

    embeddings: Any = create_embeddings(options)

    assert isinstance(embeddings, AzureOpenAIEmbeddings)
    assert embeddings.deployment == "emb"


def should_build_openai_embeddings_when_provider_is_openai() -> None:
    options = AIOptions(
        embedding=ModelOptions(
            provider=ProviderType.OPENAI, model="text-embedding-3-small", api_key="key"
        )
    )

    embeddings: Any = create_embeddings(options)

    assert isinstance(embeddings, OpenAIEmbeddings)
    assert embeddings.model == "text-embedding-3-small"
