"""Raised when a stock quantity exceeds the maximum threshold."""

from platform_core.exceptions import ConflictDomainException


class MaxStockThresholdReachedException(ConflictDomainException):
    def __init__(self, *, quantity: int, max_threshold: int) -> None:
        super().__init__(
            f"Stock quantity {quantity} exceeds the maximum stock threshold {max_threshold}."
        )
        self.quantity = quantity
        self.max_threshold = max_threshold
