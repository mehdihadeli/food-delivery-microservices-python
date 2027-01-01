"""Settings and entity base for the vector database."""

import re
from enum import StrEnum
from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_VECTOR_SIZE = 1536


class VectorDBType(StrEnum):
    """Vector database backends."""

    QDRANT = "qdrant"
    IN_MEMORY = "in_memory"


class VectorStoreOptions(BaseSettings):
    """Connection settings, read from ``VECTOR_STORE_*`` environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="VECTOR_STORE_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    host: str = Field(default="localhost", description="Qdrant host name.")
    api_key: SecretStr | None = Field(default=None, description="Qdrant API key.")
    use_https: bool = Field(default=False, description="Connect over TLS.")
    port: int = Field(default=6334, ge=1, le=65535, description="Qdrant gRPC port.")
    prefer_grpc: bool = Field(default=True, description="Use gRPC instead of REST.")


class VectorEntity(BaseModel):
    """Base class of records stored in a vector collection.

    Subclasses add the payload fields they want to filter on. ``description`` holds the merged
    text that is embedded and searched by keyword, for example
    ``f"{product.name} {product.price} {product.description}"``.
    """

    id: UUID = Field(description="Identifier of the source entity.")
    description: str | None = Field(
        default=None,
        description="Text that is embedded and used for keyword search.",
    )
    vector: list[float] = Field(
        default_factory=list,
        description="Embedding of `description`, filled in by the ingestor.",
    )

    # Names of payload fields that hold searchable text; indexed for keyword search.
    full_text_fields: ClassVar[tuple[str, ...]] = ("description",)


_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def collection_name_for(entity_type: type[VectorEntity]) -> str:
    """Return the snake_case collection name, like ``ProductVector`` -> ``product_vector``."""
    return _CAMEL_BOUNDARY.sub("_", entity_type.__name__).lower()
