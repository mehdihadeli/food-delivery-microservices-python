from platform_ai import (
    MAX_OUTPUT_TOKENS,
    AIOptions,
    ModelOptions,
    ProviderType,
    get_default_chat_defaults,
    get_provider_chat_defaults,
)


def should_disable_thinking_and_set_token_limits_when_building_default_chat_defaults() -> None:
    defaults = get_default_chat_defaults(AIOptions(temperature=0.3))

    assert defaults.temperature == 0.3
    assert defaults.max_output_tokens == MAX_OUTPUT_TOKENS
    assert defaults.tool_choice == "auto"
    assert defaults.allow_multiple_tool_calls is False
    assert defaults.additional_properties == {
        "think": False,
        "temperature": 0.3,
        "num_predict": MAX_OUTPUT_TOKENS,
        "max_tokens": MAX_OUTPUT_TOKENS,
    }


def should_set_ollama_specific_properties_when_provider_is_ollama() -> None:
    defaults = get_provider_chat_defaults(AIOptions())

    assert defaults.additional_properties == {
        "think": False,
        "temperature": 0.8,
        "num_predict": MAX_OUTPUT_TOKENS,
    }


def should_leave_properties_empty_when_provider_is_azure_or_openai() -> None:
    for provider in (ProviderType.AZURE, ProviderType.OPENAI):
        options = AIOptions(chat=ModelOptions(provider=provider))

        defaults = get_provider_chat_defaults(options)

        assert defaults.additional_properties == {}
        assert defaults.temperature == 0.8


def should_let_extension_data_override_defaults_when_keys_collide() -> None:
    options = AIOptions(chat_extension_data={"think": True, "top_k": 5})

    defaults = get_provider_chat_defaults(options)

    assert defaults.additional_properties["think"] is True
    assert defaults.additional_properties["top_k"] == 5
    assert defaults.additional_properties["num_predict"] == MAX_OUTPUT_TOKENS
