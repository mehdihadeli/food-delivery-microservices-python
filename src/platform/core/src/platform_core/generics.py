"""Reflection helpers for generic request types."""

from types import get_original_bases
from typing import get_args, get_origin

from platform_abstractions.commands import Command
from platform_abstractions.queries import Query


def response_type_of(request_type: type) -> object | None:
    """Reads ``TResponse`` from ``class Foo(Query[TResponse])`` or ``Command[TResponse]``.

    Returns ``None`` when the request does not declare a response type. The result may be a
    generic alias such as ``list[Item]``, which pydantic-based serializers accept.
    """
    for cls in request_type.__mro__:
        for base in get_original_bases(cls):
            origin = get_origin(base)
            if origin in {Query, Command}:
                arguments = get_args(base)
                if arguments:
                    return arguments[0]
    return None
