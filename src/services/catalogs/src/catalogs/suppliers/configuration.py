"""Supplier module dependency registration."""

from dishka import Provider, Scope, provide

from catalogs.suppliers.contracts import SupplierChecker
from catalogs.suppliers.features.supplier_created.v1.supplier_created_handler import (
    SupplierCreatedHandler,
)
from catalogs.suppliers.features.supplier_deleted.v1.supplier_deleted_handler import (
    SupplierDeletedHandler,
)
from catalogs.suppliers.features.supplier_updated.v1.supplier_updated_handler import (
    SupplierUpdatedHandler,
)
from catalogs.suppliers.services.supplier_checker import SqlAlchemySupplierChecker
from food_delivery_contracts.catalogs.events import (
    SupplierCreatedV1,
    SupplierDeletedV1,
    SupplierUpdatedV1,
)
from platform_core.event_bus import EventHandlerRegistry

SUPPLIER_EVENTS: tuple[type, ...] = (SupplierCreatedV1, SupplierUpdatedV1, SupplierDeletedV1)


def register_supplier_handlers(event_handlers: EventHandlerRegistry) -> None:
    event_handlers.register(SupplierCreatedHandler)
    event_handlers.register(SupplierUpdatedHandler)
    event_handlers.register(SupplierDeletedHandler)


class SuppliersProvider(Provider):
    checker_service = provide(SqlAlchemySupplierChecker, scope=Scope.REQUEST)
    created_handler = provide(SupplierCreatedHandler, scope=Scope.REQUEST)
    updated_handler = provide(SupplierUpdatedHandler, scope=Scope.REQUEST)
    deleted_handler = provide(SupplierDeletedHandler, scope=Scope.REQUEST)

    @provide(scope=Scope.REQUEST)
    def checker(self, checker: SqlAlchemySupplierChecker) -> SupplierChecker:
        return checker
