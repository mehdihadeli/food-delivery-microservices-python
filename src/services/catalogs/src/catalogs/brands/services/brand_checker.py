"""Database-backed brand existence checks."""

from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.brands.models import Brand
from catalogs.brands.models.value_objects import BrandId


class SqlAlchemyBrandChecker:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def brand_exists(self, brand_id: BrandId) -> bool:
        return await self._session.get(Brand, brand_id.value) is not None
