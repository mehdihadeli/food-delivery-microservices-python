"""Database-backed category existence checks."""

from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.categories.models import Category
from catalogs.categories.models.value_objects import CategoryId


class SqlAlchemyCategoryChecker:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def category_exists(self, category_id: CategoryId) -> bool:
        return await self._session.get(Category, category_id.value) is not None
