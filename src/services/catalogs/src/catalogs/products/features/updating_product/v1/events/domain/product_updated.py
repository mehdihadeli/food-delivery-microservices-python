from dataclasses import dataclass

from platform_core.events import DomainEventBase


@dataclass(frozen=True, kw_only=True)
class ProductUpdated(DomainEventBase):
    product_id: int
    name: str
    status: str
