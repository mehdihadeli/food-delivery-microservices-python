from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductRestockThresholdChanged(DomainEventBase):
    product_id: int
    restock_threshold: int
