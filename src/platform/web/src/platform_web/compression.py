"""Response compression (zstd, brotli and gzip, negotiated from Accept-Encoding)."""

from fastapi import FastAPI
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette_compress import CompressMiddleware


class CompressionOptions(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COMPRESSION_", env_nested_delimiter="__")

    minimum_size: int = Field(default=500, ge=0, description="Smallest body (bytes) to compress.")
    # Level 1/quality 1 is the "fastest" setting used by the .NET building block.
    gzip_level: int = Field(default=1, ge=0, le=9)
    brotli_quality: int = Field(default=1, ge=0, le=11)
    zstd_level: int = Field(default=1, le=22)


def add_compression(app: FastAPI, options: CompressionOptions | None = None) -> None:
    options = options or CompressionOptions()
    app.add_middleware(
        CompressMiddleware,
        minimum_size=options.minimum_size,
        gzip_level=options.gzip_level,
        brotli_quality=options.brotli_quality,
        zstd_level=options.zstd_level,
    )
