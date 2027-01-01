import os

from pydantic import SecretStr

from platform_ai import AIOptions, ModelOptions, ProviderType
from platform_core.environment import load_environment


def deepseek_options() -> AIOptions:
    """Read DEEPSEEK_API_KEY from the environment, falling back to the root .env file."""
    load_environment()
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        message = "Set DEEPSEEK_API_KEY in the environment or the root .env file."
        raise SystemExit(message)
    return AIOptions(
        chat=ModelOptions(
            provider=ProviderType.OPENAI,
            model=os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
            endpoint="https://api.deepseek.com",
            api_key=SecretStr(key),
        ),
        temperature=0.2,
    )
