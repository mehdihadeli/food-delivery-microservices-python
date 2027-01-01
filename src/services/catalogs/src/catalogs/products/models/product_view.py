"""Product projection persisted by domain-event handlers."""

from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from catalogs.shared.data.catalogs_migration_schema import SCHEMA
from platform_persistence_postgres.base import Base, ColumnLength


class ProductView(Base):
    """Denormalised read row per product, written by the domain-event handlers."""

    __tablename__ = "product_views"
    __table_args__ = ({"schema": SCHEMA},)

    product_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    product_name: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM), index=True)
    category_id: Mapped[int] = mapped_column(BigInteger)
    category_name: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM))
    supplier_id: Mapped[int] = mapped_column(BigInteger)
    supplier_name: Mapped[str | None] = mapped_column(String(ColumnLength.MEDIUM), default=None)
    brand_id: Mapped[int] = mapped_column(BigInteger)
    brand_name: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM))
