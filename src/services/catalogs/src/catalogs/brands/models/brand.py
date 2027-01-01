"""The Brand aggregate."""

from typing import Self

from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from catalogs.brands.models.value_objects import BrandId, BrandName
from catalogs.shared.data.catalogs_migration_schema import SCHEMA
from platform_core.domain.aggregate import Aggregate
from platform_persistence_postgres.base import AuditMixin, Base, ColumnLength


class Brand(AuditMixin, Aggregate[int], Base):
    __tablename__ = "brands"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM))

    @classmethod
    def create(cls, *, brand_id: BrandId, name: BrandName) -> Self:
        return cls(id=brand_id.value, name=name.value)

    def rename(self, name: BrandName) -> None:
        self.name = name.value
