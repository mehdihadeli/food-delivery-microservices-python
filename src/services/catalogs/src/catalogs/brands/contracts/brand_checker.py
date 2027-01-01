"""Brand existence contract."""

from typing import Protocol

from catalogs.brands.models.value_objects import BrandId


class BrandChecker(Protocol):
    async def brand_exists(self, brand_id: BrandId) -> bool: ...
