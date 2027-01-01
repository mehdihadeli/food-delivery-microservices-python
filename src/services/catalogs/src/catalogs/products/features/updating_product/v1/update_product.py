"""Command and handler for updating a product."""

from dataclasses import dataclass

from mediatr import Mediator
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.brands.contracts import BrandChecker
from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.contracts import CategoryChecker
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.caching import product_cache_key
from catalogs.products.exceptions import ProductNotFoundException
from catalogs.products.models import Product, ProductColor, ProductStatus, ProductType
from catalogs.products.models.value_objects import (
    Dimensions,
    Price,
    ProductDescription,
    ProductId,
    ProductName,
    ProductSize,
)
from catalogs.suppliers.contracts import SupplierChecker
from catalogs.suppliers.models.value_objects import SupplierId
from platform_abstractions.caching import InvalidateCacheRequest
from platform_abstractions.commands import Command, TxRequest


@dataclass(frozen=True, slots=True, kw_only=True)
class UpdateProduct(Command[None], TxRequest, InvalidateCacheRequest):
    product_id: ProductId
    name: ProductName
    price: Price
    restock_threshold: int
    max_stock_threshold: int
    size: ProductSize
    color: ProductColor
    product_type: ProductType
    status: ProductStatus
    dimensions: Dimensions
    category_id: CategoryId
    supplier_id: SupplierId
    brand_id: BrandId
    description: ProductDescription | None = None

    @property
    def cache_keys(self) -> list[str]:
        return [product_cache_key(self.product_id.value)]


@Mediator.handler
class UpdateProductHandler:
    def __init__(
        self,
        session: AsyncSession,
        brand_checker: BrandChecker,
        category_checker: CategoryChecker,
        supplier_checker: SupplierChecker,
    ) -> None:
        self._session = session
        self._brand_checker = brand_checker
        self._category_checker = category_checker
        self._supplier_checker = supplier_checker

    async def handle(self, request: UpdateProduct) -> None:
        product = await self._session.get(Product, request.product_id.value)
        if product is None:
            raise ProductNotFoundException(request.product_id.value)

        # The information text is not part of this update, so the stored value is kept.
        product.change_details(
            name=request.name,
            status=request.status,
            product_type=request.product_type,
            size=request.size,
            color=request.color,
            dimensions=request.dimensions,
            information=product.product_information,
            description=request.description,
        )
        product.change_price(request.price)
        product.change_stock_thresholds(
            restock_threshold=request.restock_threshold,
            max_threshold=request.max_stock_threshold,
        )
        await product.change_category(request.category_id, self._category_checker)
        await product.change_brand(request.brand_id, self._brand_checker)
        await product.change_supplier(request.supplier_id, self._supplier_checker)
