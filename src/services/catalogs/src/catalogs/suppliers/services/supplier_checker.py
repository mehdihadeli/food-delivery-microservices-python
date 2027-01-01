"""Database-backed supplier existence checks."""

from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.suppliers.models import Supplier
from catalogs.suppliers.models.value_objects import SupplierId


class SqlAlchemySupplierChecker:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def supplier_exists(self, supplier_id: SupplierId) -> bool:
        return await self._session.get(Supplier, supplier_id.value) is not None
