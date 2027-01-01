from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductStockReplenished(DomainEventBase):
    product_id: int
    replenished_quantity: int
    available_stock: int
