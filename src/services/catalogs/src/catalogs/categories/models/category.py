"""The Category aggregate."""

from typing import Self

from sqlalchemy import BigInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from catalogs.categories.models.value_objects import (
    CategoryCode,
    CategoryDescription,
    CategoryId,
    CategoryImageUrl,
    CategoryName,
)
from catalogs.shared.data.catalogs_migration_schema import SCHEMA
from platform_core.domain.aggregate import Aggregate
from platform_persistence_postgres.base import AuditMixin, Base, ColumnLength


class Category(AuditMixin, Aggregate[int], Base):
    __tablename__ = "categories"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM))
    code: Mapped[str] = mapped_column(String(ColumnLength.NORMAL))
    image_url: Mapped[str] = mapped_column(String(ColumnLength.EXTRA_LONG))
    description: Mapped[str | None] = mapped_column(Text, default=None)

    @classmethod
    def create(
        cls,
        *,
        category_id: CategoryId,
        name: CategoryName,
        code: CategoryCode,
        image_url: CategoryImageUrl,
        description: CategoryDescription | None = None,
    ) -> Self:
        return cls(
            id=category_id.value,
            name=name.value,
            code=code.value,
            image_url=image_url.value,
            description=description.value if description else None,
        )

    def update_details(
        self,
        *,
        name: CategoryName,
        code: CategoryCode,
        image_url: CategoryImageUrl,
        description: CategoryDescription | None = None,
    ) -> None:
        self.name = name.value
        self.code = code.value
        self.image_url = image_url.value
        self.description = description.value if description else None

    def __str__(self) -> str:
        return f"{self.name} - {self.code}"
