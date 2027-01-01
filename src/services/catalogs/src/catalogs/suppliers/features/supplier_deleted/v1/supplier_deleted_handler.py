"""Flags the supplier removed on supplier-deleted; products keep their reference."""

from logging import getLogger

from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.suppliers.services.supplier_upsert import find_supplier_including_deleted
from food_delivery_contracts.catalogs.events import SupplierDeletedV1
from platform_abstractions.events import EventHandler

logger = getLogger(__name__)


class SupplierDeletedHandler(EventHandler[SupplierDeletedV1]):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, event: SupplierDeletedV1) -> None:
        supplier = await find_supplier_including_deleted(self._session, event.id)
        if supplier is None:
            logger.warning("Ignoring deletion of unknown supplier %d", event.id)
            return
        supplier.is_deleted = True
