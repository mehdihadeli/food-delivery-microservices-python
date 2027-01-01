"""Category existence contract."""

from typing import Protocol

from catalogs.categories.models.value_objects import CategoryId


class CategoryChecker(Protocol):
    async def category_exists(self, category_id: CategoryId) -> bool: ...
