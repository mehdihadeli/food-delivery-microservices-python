from dataclasses import dataclass

from catalogs.brands.contracts import BrandChecker
from catalogs.brands.exceptions import BrandNotFoundException
from catalogs.brands.models.value_objects import BrandId


@dataclass(frozen=True, slots=True)
class BrandShouldExistRule:
    checker: BrandChecker
    brand_id: BrandId

    async def check(self) -> None:
        if not await self.checker.brand_exists(self.brand_id):
            raise BrandNotFoundException(self.brand_id.value)
