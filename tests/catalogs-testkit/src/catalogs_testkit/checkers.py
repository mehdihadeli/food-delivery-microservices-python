"""In-memory reference checkers for tests that need no database."""

from dataclasses import dataclass, field

from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.models.value_objects import CategoryId
from catalogs.suppliers.models.value_objects import SupplierId


@dataclass
class InMemoryReferenceChecker:
    """Implements the brand, category and supplier checkers over sets of known ids."""

    brand_ids: set[int] = field(default_factory=set)
    category_ids: set[int] = field(default_factory=set)
    supplier_ids: set[int] = field(default_factory=set)

    async def brand_exists(self, brand_id: BrandId) -> bool:
        return brand_id.value in self.brand_ids

    async def category_exists(self, category_id: CategoryId) -> bool:
        return category_id.value in self.category_ids

    async def supplier_exists(self, supplier_id: SupplierId) -> bool:
        return supplier_id.value in self.supplier_ids
