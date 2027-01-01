from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Self

from catalogs.shared.exceptions import InvalidValueException
from platform_core.domain.value_objects import ValueObject
from platform_persistence_postgres.base import PRICE_PRECISION, PRICE_SCALE

MAX_PRICE = Decimal(10) ** (PRICE_PRECISION - PRICE_SCALE)


@dataclass(frozen=True, slots=True)
class Price(ValueObject):
    """An amount greater than zero with at most two decimal places and 16 integer digits."""

    value: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.value, Decimal) or not self.value.is_finite() or self.value <= 0:
            message = "'Price' must be an amount greater than zero."
            raise InvalidValueException(message)
        exponent = self.value.as_tuple().exponent
        if not isinstance(exponent, int) or exponent < -PRICE_SCALE:
            message = f"'Price' must have at most {PRICE_SCALE} decimal places."
            raise InvalidValueException(message)
        if self.value >= MAX_PRICE:
            message = "'Price' is too large."
            raise InvalidValueException(message)

    @classmethod
    def of(cls, value: Decimal | int | str) -> Self:
        try:
            return cls(Decimal(value))
        except InvalidOperation:
            message = f"'{value}' is not a valid price."
            raise InvalidValueException(message) from None
