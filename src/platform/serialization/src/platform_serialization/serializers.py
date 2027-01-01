"""Pydantic-backed serializers producing JSON or MessagePack payloads.

Pydantic validates on the way in, so stdlib dataclasses, pydantic models, enums, UUIDs, datetimes
and decimals round-trip without per-type converters (the role MemoryPack/System.Text.Json
converters play in .NET).
"""

from abc import ABC, abstractmethod
from enum import StrEnum
from functools import lru_cache
from logging import getLogger

import msgpack
from pydantic import TypeAdapter, ValidationError
from pydantic_core import PydanticSerializationError

from platform_serialization.errors import SerializationException

logger = getLogger(__name__)


class SerializationFormat(StrEnum):
    JSON = "json"
    MESSAGE_PACK = "message_pack"


@lru_cache(maxsize=1024)
def _adapter[T](value_type: type[T]) -> TypeAdapter[T]:
    return TypeAdapter(value_type)


class PrimitiveSerializer(ABC):
    """Base serializer working through JSON-compatible primitives (dict, list, str, int...)."""

    @property
    @abstractmethod
    def content_type(self) -> str: ...

    @abstractmethod
    def encode(self, primitives: object) -> bytes:
        """Encode JSON-compatible primitives to wire bytes."""

    @abstractmethod
    def decode(self, data: bytes) -> object:
        """Decode wire bytes to JSON-compatible primitives."""

    def to_primitives(self, value: object) -> object:
        try:
            return _adapter(type(value)).dump_python(value, mode="json")
        except (PydanticSerializationError, TypeError, ValueError) as exc:
            logger.exception("Cannot convert %s to primitives", type(value).__name__)
            message = f"Cannot serialize value of type {type(value).__name__}."
            raise SerializationException(message, cause=exc) from exc

    def from_primitives[T](self, primitives: object, value_type: type[T]) -> T:
        try:
            return _adapter(value_type).validate_python(primitives)
        except ValidationError as exc:
            logger.exception("Cannot convert primitives to %s", value_type.__name__)
            message = f"Cannot deserialize value as {value_type.__name__}."
            raise SerializationException(message, cause=exc) from exc

    def serialize(self, value: object) -> bytes:
        return self.encode(self.to_primitives(value))

    def deserialize[T](self, data: bytes, value_type: type[T]) -> T:
        return self.from_primitives(self.decode(data), value_type)


class JsonSerializer(PrimitiveSerializer):
    """Default serializer: compact UTF-8 JSON."""

    @property
    def content_type(self) -> str:
        return "application/json"

    def serialize(self, value: object) -> bytes:
        try:
            return _adapter(type(value)).dump_json(value)
        except (PydanticSerializationError, TypeError, ValueError) as exc:
            logger.exception("Cannot serialize %s as JSON", type(value).__name__)
            message = f"Cannot serialize value of type {type(value).__name__}."
            raise SerializationException(message, cause=exc) from exc

    def deserialize[T](self, data: bytes, value_type: type[T]) -> T:
        try:
            return _adapter(value_type).validate_json(data)
        except ValidationError as exc:
            logger.exception("Cannot deserialize JSON as %s", value_type.__name__)
            message = f"Cannot deserialize value as {value_type.__name__}."
            raise SerializationException(message, cause=exc) from exc

    def encode(self, primitives: object) -> bytes:
        return TypeAdapter(object).dump_json(primitives)

    def decode(self, data: bytes) -> object:
        try:
            return TypeAdapter(object).validate_json(data)
        except ValidationError as exc:
            logger.exception("Invalid JSON payload")
            message = "Payload is not valid JSON."
            raise SerializationException(message, cause=exc) from exc


class MessagePackSerializer(PrimitiveSerializer):
    """Compact binary serializer for high-volume cache and bus payloads."""

    @property
    def content_type(self) -> str:
        return "application/x-msgpack"

    def encode(self, primitives: object) -> bytes:
        try:
            return msgpack.packb(primitives, use_bin_type=True)
        except (TypeError, ValueError, OverflowError) as exc:
            logger.exception("Cannot encode MessagePack payload")
            message = "Cannot encode value as MessagePack."
            raise SerializationException(message, cause=exc) from exc

    def decode(self, data: bytes) -> object:
        try:
            return msgpack.unpackb(data, raw=False, strict_map_key=False)
        except (msgpack.UnpackException, ValueError, TypeError) as exc:
            logger.exception("Invalid MessagePack payload")
            message = "Payload is not valid MessagePack."
            raise SerializationException(message, cause=exc) from exc


def create_serializer(serialization_format: SerializationFormat | str) -> PrimitiveSerializer:
    """Build the serializer for a format; raises ``ValueError`` for unknown formats."""
    match SerializationFormat(serialization_format):
        case SerializationFormat.JSON:
            return JsonSerializer()
        case SerializationFormat.MESSAGE_PACK:
            return MessagePackSerializer()
