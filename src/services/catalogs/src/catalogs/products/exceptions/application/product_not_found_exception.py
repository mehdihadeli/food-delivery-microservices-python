"""Raised when a product does not exist."""

from platform_core.exceptions import NotFoundDomainException


class ProductNotFoundException(NotFoundDomainException):
    def __init__(self, product_id: int) -> None:
        super().__init__(f"Product with id '{product_id}' not found.")
        self.product_id = product_id
