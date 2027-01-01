"""Command, validator and handler for creating a product."""

from dataclasses import dataclass

from mediatr import Mediator
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.brands.contracts import BrandChecker
from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.contracts import CategoryChecker
from catalogs.categories.exceptions import CategoryNotFoundException
from catalogs.categories.models import Category
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.models import (
    Product,
    ProductColor,
    ProductImage,
    ProductStatus,
    ProductType,
)
from catalogs.products.models.value_objects import (
    Dimensions,
    ImageUrl,
    Price,
    ProductDescription,
    ProductId,
    ProductInformation,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.suppliers.contracts import SupplierChecker
from catalogs.suppliers.models.value_objects import SupplierId
from platform_abstractions.commands import Command, TxRequest
from platform_core.ids import SnowflakeIdGenerator
from platform_validation import RuleValidator


@dataclass(frozen=True, slots=True)
class CreateProductImage:
    url: ImageUrl
    is_main: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateProduct(Command[int], TxRequest):
    name: ProductName
    price: Price
    stock: Stock
    size: ProductSize
    color: ProductColor
    product_type: ProductType
    dimensions: Dimensions
    category_id: CategoryId
    supplier_id: SupplierId
    brand_id: BrandId
    status: ProductStatus = ProductStatus.AVAILABLE
    description: ProductDescription | None = None
    images: tuple[CreateProductImage, ...] = ()


class CreateProductValidator(RuleValidator[CreateProduct]):
    def __init__(self) -> None:
        super().__init__()
        self.rule_for("images", lambda request: request.images).must(
            lambda images, _: sum(image.is_main for image in images) <= 1,
            "At most one image can be the main image.",
        )


@Mediator.handler
class CreateProductHandler:
    def __init__(
        self,
        session: AsyncSession,
        ids: SnowflakeIdGenerator,
        brand_checker: BrandChecker,
        category_checker: CategoryChecker,
        supplier_checker: SupplierChecker,
    ) -> None:
        self._session = session
        self._ids = ids
        self._brands = brand_checker
        self._categories = category_checker
        self._suppliers = supplier_checker

    async def handle(self, request: CreateProduct) -> int:
        images = []
        for item in request.images:
            image = ProductImage.create(image_url=item.url, is_main=item.is_main)
            image.id = self._ids.new_id()
            images.append(image)
        # The integration event carries the category name, so resolve it in this transaction.
        category = await self._session.get(Category, request.category_id.value)
        if category is None:
            raise CategoryNotFoundException(request.category_id.value)
        product = await Product.create(
            product_id=ProductId(self._ids.new_id()),
            name=request.name,
            price=request.price,
            stock=request.stock,
            size=request.size,
            color=request.color,
            product_type=request.product_type,
            dimensions=request.dimensions,
            information=ProductInformation(title=request.name.value, content=request.name.value),
            category_id=request.category_id,
            category_name=category.name,
            supplier_id=request.supplier_id,
            brand_id=request.brand_id,
            supplier_checker=self._suppliers,
            brand_checker=self._brands,
            category_checker=self._categories,
            description=request.description,
            status=request.status,
            images=images,
        )
        self._session.add(product)
        return product.id
