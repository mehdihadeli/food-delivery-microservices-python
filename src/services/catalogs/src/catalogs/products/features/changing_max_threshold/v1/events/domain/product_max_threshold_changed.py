from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductMaxThresholdChanged(DomainEventBase):
    product_id: int
    max_stock_threshold: int
