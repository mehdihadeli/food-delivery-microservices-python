from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductSupplierChanged(DomainEventBase):
    product_id: int
    supplier_id: int
