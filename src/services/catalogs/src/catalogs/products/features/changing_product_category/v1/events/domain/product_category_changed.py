from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductCategoryChanged(DomainEventBase):
    product_id: int
    category_id: int
