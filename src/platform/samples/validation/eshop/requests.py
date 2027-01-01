"""Request shapes accepted by the food e-shop order endpoint."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, kw_only=True)
class PlaceOrderRequest:
    """A customer's request to place an order for one restaurant."""

    customer_name: str
    customer_email: str
    restaurant_id: UUID
    item_name: str
    quantity: int
    delivery_note: str | None = None
