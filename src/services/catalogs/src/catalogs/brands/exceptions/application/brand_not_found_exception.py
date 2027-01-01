"""Raised when a brand does not exist."""

from platform_core.exceptions import NotFoundDomainException


class BrandNotFoundException(NotFoundDomainException):
    def __init__(self, brand_id: int) -> None:
        super().__init__(f"Brand with id '{brand_id}' not found.")
        self.brand_id = brand_id
