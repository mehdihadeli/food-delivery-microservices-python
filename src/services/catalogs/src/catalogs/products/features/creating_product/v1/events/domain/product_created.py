from dataclasses import dataclass
from decimal import Decimal

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductCreated(DomainEventBase):
    product_id: int
    name: str
    description: str | None
    price: Decimal
    size: str
    color: str
    status: str
    product_type: str
    category_id: int
    category_name: str
    supplier_id: int
    brand_id: int
    available_stock: int
    restock_threshold: int
    max_stock_threshold: int
