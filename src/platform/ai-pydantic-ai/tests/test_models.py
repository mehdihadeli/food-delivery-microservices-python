"""Tests for model, provider and embedder factories."""

from typing import Any, cast

import pytest
from pydantic_ai.embeddings import Embedder
from pydantic_ai.models.openai import OpenAIChatModel

from platform_ai import AIConfigurationError, AIOptions, ModelOptions, ProviderType
from platform_ai_pydantic_ai import (
    create_chat_model,
    create_embedder,
    create_model_settings,
    create_provider,
)


def should_use_local_openai_compatible_endpoint_when_provider_is_ollama(
    ollama_options: AIOptions,
) -> None:
    model = create_chat_model(ollama_options)

    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "qwen3:0.6b"
    assert str(model.client.base_url) == "http://localhost:11434/v1/"


@pytest.mark.parametrize(
    "endpoint",
    ["http://ollama:11434", "http://ollama:11434/", "http://ollama:11434/v1"],
)
def should_append_v1_once_when_ollama_endpoint_is_configured(endpoint: str) -> None:
    section = ModelOptions(provider=ProviderType.OLLAMA, model="m", endpoint=endpoint)

    provider = create_provider(section)

    assert str(provider.client.base_url) == "http://ollama:11434/v1/"


def should_use_deployment_name_as_model_when_provider_is_azure() -> None:
    options = AIOptions(
        chat=ModelOptions(
            provider=ProviderType.AZURE,
            endpoint="https://example.openai.azure.com",
            api_key="key",
            api_version="2024-06-01",
            deployment_name="gpt-deployment",
        )
    )

    model = create_chat_model(options)

    assert model.model_name == "gpt-deployment"
    assert "example.openai.azure.com" in str(model.client.base_url)


def should_require_api_version_when_provider_is_azure() -> None:
    section = ModelOptions(
        provider=ProviderType.AZURE,
        endpoint="https://example.openai.azure.com",
        api_key="key",
        deployment_name="gpt",
    )

    with pytest.raises(AIConfigurationError, match="api_version"):
        create_provider(section)


def should_use_openai_endpoint_when_provider_is_openai() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OPENAI, model="gpt-4o", api_key="k")
    )

    model = create_chat_model(options)

    assert model.model_name == "gpt-4o"
    assert str(model.client.base_url) == "https://api.openai.com/v1/"


def should_honour_custom_endpoint_when_provider_is_openai() -> None:
    section = ModelOptions(
        provider=ProviderType.OPENAI,
        model="gpt-4o",
        api_key="k",
        endpoint="https://gateway.internal/v1",
    )

    assert str(create_provider(section).client.base_url) == "https://gateway.internal/v1/"


def should_fail_before_building_model_when_chat_section_is_incomplete() -> None:
    options = AIOptions(chat=ModelOptions(provider=ProviderType.OPENAI, model="gpt-4o"))

    with pytest.raises(AIConfigurationError, match="api_key"):
        create_chat_model(options)


def should_fail_when_only_an_endpoint_is_given_without_a_model_name() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OLLAMA, endpoint="http://localhost:11434")
    )

    with pytest.raises(AIConfigurationError, match="model name"):
        create_chat_model(options)


def should_fail_when_embedding_section_is_not_configured() -> None:
    with pytest.raises(AIConfigurationError, match="Embedding"):
        create_embedder(AIOptions())


def should_build_embedder_when_embedding_section_is_configured(ollama_options: AIOptions) -> None:
    embedder = create_embedder(ollama_options)

    assert isinstance(embedder, Embedder)
    assert getattr(embedder.model, "model_name", None) == "all-minilm"


def should_map_chat_defaults_to_model_settings_when_provider_is_ollama(
    ollama_options: AIOptions,
) -> None:
    settings = create_model_settings(ollama_options)

    assert settings["temperature"] == 0.8
    assert settings["max_tokens"] == 10_000
    assert settings["tool_choice"] == "auto"
    assert settings["parallel_tool_calls"] is False
    assert settings["extra_body"] == {"think": False, "num_predict": 10_000}


def should_omit_extra_body_when_provider_has_no_extras() -> None:
    options = AIOptions(chat=ModelOptions(provider=ProviderType.OPENAI, model="m", api_key="k"))

    assert "extra_body" not in create_model_settings(options)


def should_apply_user_extension_data_last_when_building_settings() -> None:
    options = AIOptions(
        chat=ModelOptions(provider=ProviderType.OLLAMA, model="m"),
        chat_extension_data={"think": True, "seed": 7},
    )

    extra_body = cast("dict[str, Any]", create_model_settings(options)["extra_body"])
    assert extra_body["think"] is True
    assert extra_body["seed"] == 7
