from dataclasses import dataclass

from catalogs.categories.contracts import CategoryChecker
from catalogs.categories.exceptions import CategoryNotFoundException
from catalogs.categories.models.value_objects import CategoryId


@dataclass(frozen=True, slots=True)
class CategoryShouldExistRule:
    checker: CategoryChecker
    category_id: CategoryId

    async def check(self) -> None:
        if not await self.checker.category_exists(self.category_id):
            raise CategoryNotFoundException(self.category_id.value)
