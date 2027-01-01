"""Command and handler for placing a food e-shop order."""

import zlib
from dataclasses import dataclass
from decimal import Decimal
from logging import getLogger

from eshop.domain import Email, Money
from platform_abstractions.commands import Command

logger = getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class PlaceOrder(Command[str]):
    """Places an order and returns its confirmation code."""

    customer_email: str
    item_name: str
    unit_price: Decimal
    quantity: int


class PlaceOrderHandler:
    """Builds the order total from value objects, then returns a confirmation code."""

    async def handle(self, command: PlaceOrder) -> str:
        email = Email(command.customer_email)
        total = Money(amount=command.unit_price).multiply(command.quantity)
        logger.info("Placing order for %s: %s", email.value, total.amount)
        checksum = zlib.crc32(f"{email.value}|{command.item_name}|{command.quantity}".encode())
        return f"ORD-{checksum % 100000:05d}"
