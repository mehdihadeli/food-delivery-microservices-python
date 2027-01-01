"""Framework-neutral chat defaults per provider, with user overrides applied last."""

from dataclasses import dataclass, field
from typing import Any, Literal

from platform_ai.options import AIOptions, ProviderType

MAX_OUTPUT_TOKENS = 10_000


@dataclass(frozen=True, slots=True, kw_only=True)
class ChatDefaults:
    """Provider-neutral chat request defaults.

    Attributes:
        temperature: Sampling temperature.
        max_output_tokens: Upper bound for generated tokens.
        tool_choice: Tool selection mode. Models decide when to call tools.
        allow_multiple_tool_calls: Whether parallel tool calls are allowed.
        additional_properties: Provider-specific settings, such as Ollama ``think``.
    """

    temperature: float
    max_output_tokens: int = MAX_OUTPUT_TOKENS
    tool_choice: Literal["auto"] = "auto"
    allow_multiple_tool_calls: bool = False
    additional_properties: dict[str, Any] = field(default_factory=dict)


def get_default_chat_defaults(options: AIOptions) -> ChatDefaults:
    """Return provider-agnostic defaults that cover every provider's token parameter names."""
    # Ollama thinking is turned off by default (https://ollama.com/blog/thinking) so answers stay
    # short; both token parameter names are set because providers differ.
    defaults: dict[str, Any] = {
        "think": False,
        "temperature": options.temperature,
        "num_predict": MAX_OUTPUT_TOKENS,
        "max_tokens": MAX_OUTPUT_TOKENS,
    }
    return ChatDefaults(
        temperature=options.temperature,
        additional_properties={**defaults, **options.chat_extension_data},
    )


def get_provider_chat_defaults(options: AIOptions) -> ChatDefaults:
    """Return defaults for the configured chat provider."""
    provider_defaults: dict[ProviderType, dict[str, Any]] = {
        ProviderType.OLLAMA: {
            "think": False,
            "temperature": options.temperature,
            "num_predict": MAX_OUTPUT_TOKENS,
        },
        ProviderType.AZURE: {},
        ProviderType.OPENAI: {},
    }
    return ChatDefaults(
        temperature=options.temperature,
        additional_properties={
            **provider_defaults[options.chat.provider],
            **options.chat_extension_data,
        },
    )
