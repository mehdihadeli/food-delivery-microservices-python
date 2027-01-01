"""Helpers for working with `enum.Enum` types as domain enumerations."""

from enum import Enum

from platform_core.exceptions import BadRequestException


def enum_from_name[E: Enum](enum_type: type[E], name: str) -> E:
    """Looks a member up by name, ignoring case.

    Raises:
        BadRequestException: If no member has that name; the message lists valid names.
    """
    for member in enum_type:
        if member.name.casefold() == name.strip().casefold():
            return member
    valid = ", ".join(member.name for member in enum_type)
    message = f"'{name}' is not a valid {enum_type.__name__}. Valid values: {valid}."
    raise BadRequestException(message)


def enum_from_value[E: Enum](enum_type: type[E], value: object) -> E:
    """Looks a member up by value.

    Raises:
        BadRequestException: If no member has that value.
    """
    try:
        return enum_type(value)
    except ValueError:
        message = f"'{value}' is not a valid {enum_type.__name__} value."
        raise BadRequestException(message) from None
