from typing import Self

from sqlalchemy import BigInteger, Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from catalogs.products.models.value_objects import ImageUrl
from catalogs.shared.data.catalogs_migration_schema import SCHEMA
from platform_core.domain.entity import Entity
from platform_persistence_postgres.base import Base, ColumnLength, CreationAuditMixin


class ProductImage(CreationAuditMixin, Entity[int], Base):
    """An image of a product. The id is generated when the product is first saved."""

    __tablename__ = "product_images"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    image_url: Mapped[str] = mapped_column(String(ColumnLength.EXTRA_LONG))
    is_main: Mapped[bool] = mapped_column(Boolean, default=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.products.id", ondelete="CASCADE"), index=True
    )

    @classmethod
    def create(cls, *, image_url: ImageUrl, is_main: bool = False) -> Self:
        return cls(image_url=image_url.value, is_main=is_main)
