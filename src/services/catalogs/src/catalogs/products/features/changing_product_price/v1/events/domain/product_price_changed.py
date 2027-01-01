from dataclasses import dataclass
from decimal import Decimal

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductPriceChanged(DomainEventBase):
    product_id: int
    price: Decimal
