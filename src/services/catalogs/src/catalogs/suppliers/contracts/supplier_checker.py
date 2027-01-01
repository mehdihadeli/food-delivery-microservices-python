"""Supplier existence contract."""

from typing import Protocol

from catalogs.suppliers.models.value_objects import SupplierId


class SupplierChecker(Protocol):
    async def supplier_exists(self, supplier_id: SupplierId) -> bool: ...
