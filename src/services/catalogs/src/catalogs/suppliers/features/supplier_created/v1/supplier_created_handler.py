"""Upserts the supplier when a supplier-created integration event is received."""

from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.suppliers.services.supplier_upsert import upsert_supplier
from food_delivery_contracts.catalogs.events import SupplierCreatedV1
from platform_abstractions.events import EventHandler


class SupplierCreatedHandler(EventHandler[SupplierCreatedV1]):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, event: SupplierCreatedV1) -> None:
        await upsert_supplier(self._session, supplier_id=event.id, name=event.name)
