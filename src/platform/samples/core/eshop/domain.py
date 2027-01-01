"""Value objects for the food e-shop core sample."""

import re
from dataclasses import dataclass
from decimal import Decimal

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True, slots=True)
class Money:
    """An amount in one currency. Rejects negative amounts at construction."""

    amount: Decimal
    currency: str = "USD"

    def __post_init__(self) -> None:
        if self.amount < 0:
            message = "money amount must not be negative"
            raise ValueError(message)

    def multiply(self, factor: int) -> "Money":
        return Money(amount=self.amount * factor, currency=self.currency)


@dataclass(frozen=True, slots=True)
class Email:
    """An email address validated once, then carried as a typed value."""

    value: str

    def __post_init__(self) -> None:
        if not _EMAIL_PATTERN.match(self.value):
            message = f"invalid email address: {self.value!r}"
            raise ValueError(message)
