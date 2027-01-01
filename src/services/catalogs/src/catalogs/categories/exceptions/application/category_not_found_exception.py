"""Raised when a category does not exist."""

from platform_core.exceptions import NotFoundDomainException


class CategoryNotFoundException(NotFoundDomainException):
    def __init__(self, category_id: int) -> None:
        super().__init__(f"Category with id '{category_id}' not found.")
        self.category_id = category_id
