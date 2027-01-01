"""Existence rules for a product's references.

The platform `BusinessRule` is synchronous, while the lookups are async, so these rules expose
an async `check()` that raises the matching not-found error.
"""

from catalogs.products.rules.brand_should_exist_rule import BrandShouldExistRule
from catalogs.products.rules.category_should_exist_rule import CategoryShouldExistRule
from catalogs.products.rules.supplier_should_exist_rule import SupplierShouldExistRule

__all__ = ["BrandShouldExistRule", "CategoryShouldExistRule", "SupplierShouldExistRule"]
