from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductRestockThresholdReached(DomainEventBase):
    product_id: int
    available_stock: int
    restock_threshold: int
