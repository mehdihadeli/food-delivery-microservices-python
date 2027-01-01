"""Naming helpers shared by messaging, caching and persistence conventions."""

import re

_FIRST_CAP = re.compile(r"(.)([A-Z][a-z]+)")
_ALL_CAP = re.compile(r"([a-z0-9])([A-Z])")


def to_snake_case(name: str) -> str:
    """Converts `OrderCreated` (or `orderCreated`) to `order_created`."""
    partial = _FIRST_CAP.sub(r"\1_\2", name)
    return _ALL_CAP.sub(r"\1_\2", partial).lower()


def underscore(value_type: type) -> str:
    """The snake_case name of a type, used for queues, exchanges and cache channels."""
    return to_snake_case(value_type.__name__)
