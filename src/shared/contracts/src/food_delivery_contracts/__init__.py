"""Contracts shared by every food delivery service: integration events and authorization names.

Services depend on this package; it never depends on a service. Importing the package registers
the stable wire name of every event with the default `TypeMapper`, so the messaging layer can
decode a payload from its `message-type` header. Use `register_contracts` to register the names
with another mapper.
"""

from food_delivery_contracts.catalogs.events import WIRE_NAMES as _CATALOGS_WIRE_NAMES
from food_delivery_contracts.customers.events import WIRE_NAMES as _CUSTOMERS_WIRE_NAMES
from food_delivery_contracts.identity.events import WIRE_NAMES as _IDENTITY_WIRE_NAMES
from platform_core.type_mapper import TypeMapper, default_type_mapper

WIRE_NAMES: dict[type, str] = {
    **_CATALOGS_WIRE_NAMES,
    **_CUSTOMERS_WIRE_NAMES,
    **_IDENTITY_WIRE_NAMES,
}


def register_contracts(type_mapper: TypeMapper) -> None:
    """Registers every event under its stable wire name."""
    for event_type, name in WIRE_NAMES.items():
        type_mapper.register(event_type, name)


register_contracts(default_type_mapper)
