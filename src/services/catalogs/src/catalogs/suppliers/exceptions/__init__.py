"""Supplier application and domain errors."""

from catalogs.suppliers.exceptions.application.supplier_not_found_exception import (
    SupplierNotFoundException,
)

__all__ = ["SupplierNotFoundException"]
