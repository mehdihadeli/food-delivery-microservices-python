"""Serialization failures."""

from platform_core.exceptions import BadRequestException


class SerializationException(BadRequestException):
    """Raised when a payload cannot be encoded or decoded."""
