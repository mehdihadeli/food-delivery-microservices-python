"""Serialization contracts."""

from typing import Protocol


class Serializer(Protocol):
    @property
    def content_type(self) -> str: ...

    def serialize(self, value: object) -> bytes: ...

    def deserialize[T](self, data: bytes, value_type: type[T]) -> T: ...


class TypeResolver(Protocol):
    """Maps stable wire names to Python types so payloads survive refactors and renames."""

    def name_of(self, value_type: type) -> str: ...

    def type_of(self, name: str) -> type: ...
