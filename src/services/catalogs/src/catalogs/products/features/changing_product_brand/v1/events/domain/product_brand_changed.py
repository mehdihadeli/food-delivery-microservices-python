from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductBrandChanged(DomainEventBase):
    product_id: int
    brand_id: int
