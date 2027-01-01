from dataclasses import dataclass

from catalogs.suppliers.contracts import SupplierChecker
from catalogs.suppliers.exceptions import SupplierNotFoundException
from catalogs.suppliers.models.value_objects import SupplierId


@dataclass(frozen=True, slots=True)
class SupplierShouldExistRule:
    checker: SupplierChecker
    supplier_id: SupplierId

    async def check(self) -> None:
        if not await self.checker.supplier_exists(self.supplier_id):
            raise SupplierNotFoundException(self.supplier_id.value)
