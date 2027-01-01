import pytest
from pydantic import SecretStr

from platform_ai import AIConfigurationError, AIOptions, ModelOptions, ProviderType


def should_default_to_ollama_provider_when_nothing_is_configured() -> None:
    options = AIOptions()

    assert options.chat.provider is ProviderType.OLLAMA
    assert options.embedding.provider is ProviderType.OLLAMA
    assert options.temperature == 0.8
    assert options.search_threshold is None
    assert options.chat_extension_data == {}


def should_read_nested_values_when_environment_uses_double_underscore(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_CHAT__PROVIDER", "azure")
    monkeypatch.setenv("AI_CHAT__API_KEY", "secret")
    monkeypatch.setenv("AI_CHAT__DEPLOYMENT_NAME", "gpt")
    monkeypatch.setenv("AI_EMBEDDING__MODEL", "all-minilm")
    monkeypatch.setenv("AI_SEARCH_THRESHOLD", "0.4")
    monkeypatch.setenv("AI_CHAT_EXTENSION_DATA__think", "true")

    options = AIOptions()

    assert options.chat.provider is ProviderType.AZURE
    assert options.chat.api_key is not None
    assert options.chat.api_key.get_secret_value() == "secret"
    assert options.chat.deployment_name == "gpt"
    assert options.embedding.model == "all-minilm"
    assert options.search_threshold == 0.4
    assert options.chat_extension_data == {"think": "true"}


def should_hide_api_key_when_model_options_are_printed() -> None:
    options = ModelOptions(provider=ProviderType.OPENAI, api_key=SecretStr("sk-123"))

    assert "sk-123" not in repr(options)


def should_raise_when_neither_endpoint_nor_model_is_set() -> None:
    with pytest.raises(AIConfigurationError, match="Chat endpoint or model is not configured"):
        ModelOptions().require_ready(role="chat")


def should_accept_ollama_when_only_model_is_set() -> None:
    ModelOptions(model="qwen3:0.6b").require_ready(role="chat")


def should_accept_ollama_when_only_endpoint_is_set() -> None:
    ModelOptions(endpoint="http://localhost:11434").require_ready(role="embedding")


def should_require_api_key_when_provider_is_openai() -> None:
    options = ModelOptions(provider=ProviderType.OPENAI, model="gpt-4o")

    with pytest.raises(AIConfigurationError, match="api_key"):
        options.require_ready(role="chat")


def should_require_endpoint_key_and_deployment_when_provider_is_azure() -> None:
    options = ModelOptions(provider=ProviderType.AZURE, model="gpt-4o")

    with pytest.raises(AIConfigurationError) as error:
        options.require_ready(role="chat")

    message = str(error.value)
    assert "endpoint" in message
    assert "deployment_name" in message
    assert "api_key" in message


def should_accept_azure_when_all_values_are_set() -> None:
    ModelOptions(
        provider=ProviderType.AZURE,
        endpoint="https://x.openai.azure.com",
        api_key=SecretStr("k"),
        deployment_name="gpt",
    ).require_ready(role="chat")


def should_reject_blank_api_key_when_provider_needs_one() -> None:
    options = ModelOptions(provider=ProviderType.OPENAI, model="m", api_key=SecretStr(""))

    with pytest.raises(AIConfigurationError, match="api_key"):
        options.require_ready(role="chat")


def should_prefer_explicit_threshold_when_resolving() -> None:
    options = AIOptions(search_threshold=0.2)

    assert options.resolve_search_threshold(0.7) == 0.7
    assert options.resolve_search_threshold() == 0.2


def should_raise_when_no_threshold_is_available() -> None:
    with pytest.raises(AIConfigurationError, match="search threshold"):
        AIOptions().resolve_search_threshold()


def should_reject_negative_maximum_invocation_count() -> None:
    with pytest.raises(ValueError, match="maximum_invocation_count"):
        AIOptions(maximum_invocation_count=-1)
