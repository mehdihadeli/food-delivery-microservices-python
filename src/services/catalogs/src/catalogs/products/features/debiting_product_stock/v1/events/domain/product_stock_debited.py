from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductStockDebited(DomainEventBase):
    product_id: int
    debited_quantity: int
    available_stock: int
