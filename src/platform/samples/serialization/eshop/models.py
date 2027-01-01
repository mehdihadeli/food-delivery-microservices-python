"""Payload shapes exchanged by the e-shop."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class OrderLine(BaseModel):
    product_id: UUID
    name: str = Field(min_length=1, max_length=120)
    quantity: int = Field(ge=1, le=99)
    unit_price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class Order(BaseModel):
    order_id: UUID
    placed_at: datetime
    customer_email: str = Field(min_length=3, max_length=254)
    lines: list[OrderLine] = Field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((line.unit_price * line.quantity for line in self.lines), Decimal(0))
