from dataclasses import dataclass
from typing import Self

from catalogs.products.exceptions import MaxStockThresholdReachedException
from catalogs.shared.exceptions import InvalidValueException
from catalogs.shared.value_objects import require_non_negative, require_positive
from platform_core.domain.value_objects import ValueObject


@dataclass(frozen=True, slots=True)
class Stock(ValueObject):
    """Available quantity with its restock and maximum thresholds."""

    available: int
    restock_threshold: int
    max_threshold: int

    def __post_init__(self) -> None:
        require_non_negative(self.available, "available")
        require_positive(self.restock_threshold, "restock threshold")
        require_positive(self.max_threshold, "max threshold")
        if self.restock_threshold > self.max_threshold:
            message = "The restock threshold must not exceed the maximum stock threshold."
            raise InvalidValueException(message)
        if self.available > self.max_threshold:
            raise MaxStockThresholdReachedException(
                quantity=self.available, max_threshold=self.max_threshold
            )

    @property
    def at_or_below_restock_threshold(self) -> bool:
        return self.available <= self.restock_threshold

    def with_available(self, available: int) -> Self:
        return type(self)(available, self.restock_threshold, self.max_threshold)

    def with_restock_threshold(self, restock_threshold: int) -> Self:
        return type(self)(self.available, restock_threshold, self.max_threshold)

    def with_max_threshold(self, max_threshold: int) -> Self:
        return type(self)(self.available, self.restock_threshold, max_threshold)
