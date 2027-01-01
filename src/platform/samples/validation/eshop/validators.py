"""Validation rules for food e-shop order requests."""

from eshop.requests import PlaceOrderRequest
from platform_validation import RuleValidator

MAX_QUANTITY = 20


class PlaceOrderValidator(RuleValidator[PlaceOrderRequest]):
    """Rules applied before a PlaceOrderRequest reaches its handler."""

    def __init__(self) -> None:
        super().__init__()
        self.rule_for("customer_name", lambda r: r.customer_name).not_empty().max_length(80)
        self.rule_for("customer_email", lambda r: r.customer_email).not_empty().matches(
            r"^[^@\s]+@[^@\s]+\.[^@\s]+$", "must be a valid email address"
        )
        self.rule_for("item_name", lambda r: r.item_name).not_empty().max_length(120)
        self.rule_for("quantity", lambda r: r.quantity).between(
            1, MAX_QUANTITY, f"must be between 1 and {MAX_QUANTITY}"
        )
        self.rule_for("delivery_note", lambda r: r.delivery_note).max_length(240)
