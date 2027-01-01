"""Shared upsert of supplier rows from supplier integration events."""

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.models.product_view import ProductView
from catalogs.suppliers.models import Supplier
from catalogs.suppliers.models.value_objects import SupplierId, SupplierName
from platform_persistence_postgres.interceptors import INCLUDE_DELETED_OPTION


async def find_supplier_including_deleted(
    session: AsyncSession, supplier_id: int
) -> Supplier | None:
    """Returns the supplier even when it is flagged removed, so a redelivery can revive it."""
    return await session.get(
        Supplier, supplier_id, execution_options={INCLUDE_DELETED_OPTION: True}
    )


async def upsert_supplier(session: AsyncSession, *, supplier_id: int, name: str) -> Supplier:
    """Inserts the supplier, or renames and revives an existing row with the same id."""
    supplier = await find_supplier_including_deleted(session, supplier_id)
    if supplier is None:
        supplier = Supplier.create(supplier_id=SupplierId(supplier_id), name=SupplierName(name))
        session.add(supplier)
    else:
        supplier.rename(SupplierName(name))
        supplier.is_deleted = False
    return supplier


async def refresh_product_view_supplier_name(
    session: AsyncSession, *, supplier_id: int, name: str
) -> None:
    """Keeps the product read model showing the current supplier name."""
    await session.execute(
        update(ProductView).where(ProductView.supplier_id == supplier_id).values(supplier_name=name)
    )
