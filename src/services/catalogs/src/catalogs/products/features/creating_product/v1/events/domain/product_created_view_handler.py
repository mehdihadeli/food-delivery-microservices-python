"""Write the product read model inside the creation transaction."""

from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.brands.exceptions import BrandNotFoundException
from catalogs.brands.models import Brand
from catalogs.categories.exceptions import CategoryNotFoundException
from catalogs.categories.models import Category
from catalogs.products.features.creating_product.v1.events.domain.product_created import (
    ProductCreated,
)
from catalogs.products.models.product_view import ProductView
from catalogs.suppliers.exceptions import SupplierNotFoundException
from catalogs.suppliers.models import Supplier
from platform_abstractions.events import DomainEventHandler


# Separate from the event because the models package imports the event.
class ProductCreatedViewHandler(DomainEventHandler[ProductCreated]):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, event: ProductCreated) -> None:
        brand = await self._session.get(Brand, event.brand_id)
        if brand is None:
            raise BrandNotFoundException(event.brand_id)
        category = await self._session.get(Category, event.category_id)
        if category is None:
            raise CategoryNotFoundException(event.category_id)
        supplier = await self._session.get(Supplier, event.supplier_id)
        if supplier is None:
            raise SupplierNotFoundException(event.supplier_id)
        self._session.add(
            ProductView(
                product_id=event.product_id,
                product_name=event.name,
                category_id=event.category_id,
                category_name=category.name,
                supplier_id=event.supplier_id,
                supplier_name=supplier.name,
                brand_id=event.brand_id,
                brand_name=brand.name,
            )
        )
