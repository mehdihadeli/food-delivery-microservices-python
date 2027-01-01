"""CORS: open in Development/Test, restricted to configured origins everywhere else."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from platform_web.environments import is_development, is_test


class CorsOptions(BaseSettings):
    """``CORS_ALLOWED_ORIGINS='["https://shop.example.com"]'`` (JSON list)."""

    model_config = SettingsConfigDict(env_prefix="CORS_", env_nested_delimiter="__")

    allowed_origins: list[str] = Field(default_factory=list, description="Origins allowed to call.")
    allowed_methods: list[str] = Field(
        default_factory=list, description="Allowed HTTP methods; empty allows any."
    )
    allowed_headers: list[str] = Field(
        default_factory=list, description="Allowed request headers; empty allows any."
    )


def add_default_cors(
    app: FastAPI, *, environment: str | None = None, options: CorsOptions | None = None
) -> None:
    """Adds the CORS middleware.

    Raises:
        ValueError: Outside Development/Test when no allowed origin is configured.
    """
    if is_development(environment) or is_test(environment):
        app.add_middleware(
            CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
        )
        return

    options = options or CorsOptions()
    if not options.allowed_origins:
        message = "CORS allowed_origins must be configured outside Development and Test."
        raise ValueError(message)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=options.allowed_origins,
        allow_methods=options.allowed_methods or ["*"],
        allow_headers=options.allowed_headers or ["*"],
    )
