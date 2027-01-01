"""The Supplier aggregate. Rows are flagged instead of deleted so products keep their reference."""

from typing import Self

from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from catalogs.shared.data.catalogs_migration_schema import SCHEMA
from catalogs.suppliers.models.value_objects import SupplierId, SupplierName
from platform_core.domain.aggregate import Aggregate
from platform_persistence_postgres.base import AuditMixin, Base, ColumnLength, SoftDeleteMixin


class Supplier(SoftDeleteMixin, AuditMixin, Aggregate[int], Base):
    __tablename__ = "suppliers"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM))

    @classmethod
    def create(cls, *, supplier_id: SupplierId, name: SupplierName) -> Self:
        return cls(id=supplier_id.value, name=name.value)

    def rename(self, name: SupplierName) -> None:
        self.name = name.value
