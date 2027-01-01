"""Raised when a supplier does not exist."""

from platform_core.exceptions import NotFoundDomainException


class SupplierNotFoundException(NotFoundDomainException):
    def __init__(self, supplier_id: int) -> None:
        super().__init__(f"Supplier with id '{supplier_id}' not found.")
        self.supplier_id = supplier_id
