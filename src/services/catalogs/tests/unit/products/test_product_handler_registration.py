"""Checks that every product request handler is registered with mediatr."""

import importlib
import inspect
import pkgutil

from mediatr import __handlers__

from catalogs import products
from catalogs.products.configuration import register_product_handlers
from platform_core.event_bus import EventHandlerRegistry
from platform_core.mediator import _request_type_of, reset_mediator_registry


def _discover_request_handlers() -> dict[type, type]:
    discovered: dict[type, type] = {}
    for module_info in pkgutil.walk_packages(products.__path__, prefix=f"{products.__name__}."):
        module = importlib.import_module(module_info.name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            request_type = _request_type_of(cls)
            if request_type is not None:
                discovered[request_type] = cls
    return discovered


def should_register_every_discovered_product_handler_when_building_the_app() -> None:
    reset_mediator_registry()
    expected = _discover_request_handlers()

    register_product_handlers(EventHandlerRegistry())

    assert len(expected) > 0
    for request_type, handler in expected.items():
        assert __handlers__.get(request_type) is handler


def should_be_idempotent_when_registering_product_handlers_twice() -> None:
    reset_mediator_registry()
    register_product_handlers(EventHandlerRegistry())
    before = dict(__handlers__)

    register_product_handlers(EventHandlerRegistry())

    assert dict(__handlers__) == before
