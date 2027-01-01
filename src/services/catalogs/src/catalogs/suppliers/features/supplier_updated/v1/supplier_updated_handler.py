"""Upserts the supplier and refreshes its product view on supplier-updated."""

from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.suppliers.services.supplier_upsert import (
    refresh_product_view_supplier_name,
    upsert_supplier,
)
from food_delivery_contracts.catalogs.events import SupplierUpdatedV1
from platform_abstractions.events import EventHandler


class SupplierUpdatedHandler(EventHandler[SupplierUpdatedV1]):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, event: SupplierUpdatedV1) -> None:
        await upsert_supplier(self._session, supplier_id=event.id, name=event.name)
        await refresh_product_view_supplier_name(
            self._session, supplier_id=event.id, name=event.name
        )
