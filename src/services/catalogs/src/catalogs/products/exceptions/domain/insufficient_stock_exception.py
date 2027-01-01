"""Raised when a debit exceeds the available stock."""

from platform_core.exceptions import ConflictDomainException


class InsufficientStockException(ConflictDomainException):
    def __init__(self, *, requested: int, available: int) -> None:
        super().__init__(f"Insufficient stock: requested {requested}, available {available}.")
        self.requested = requested
        self.available = available
