"""The Product aggregate."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Self

from sqlalchemy import BigInteger, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from catalogs.brands.contracts import BrandChecker
from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.contracts import CategoryChecker
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.exceptions import InsufficientStockException
from catalogs.products.features.changing_max_threshold.v1.events.domain.product_max_threshold_changed import (
    ProductMaxThresholdChanged,
)
from catalogs.products.features.changing_product_brand.v1.events.domain.product_brand_changed import (
    ProductBrandChanged,
)
from catalogs.products.features.changing_product_category.v1.events.domain.product_category_changed import (
    ProductCategoryChanged,
)
from catalogs.products.features.changing_product_price.v1.events.domain.product_price_changed import (
    ProductPriceChanged,
)
from catalogs.products.features.changing_product_supplier.v1.events.domain.product_supplier_changed import (
    ProductSupplierChanged,
)
from catalogs.products.features.changing_restock_threshold.v1.events.domain.product_restock_threshold_changed import (
    ProductRestockThresholdChanged,
)
from catalogs.products.features.creating_product.v1.events.domain.product_created import (
    ProductCreated,
)
from catalogs.products.features.debiting_product_stock.v1.events.domain.product_restock_threshold_reached import (
    ProductRestockThresholdReached,
)
from catalogs.products.features.debiting_product_stock.v1.events.domain.product_stock_debited import (
    ProductStockDebited,
)
from catalogs.products.features.replenishing_product_stock.v1.events.domain.product_stock_replenished import (
    ProductStockReplenished,
)
from catalogs.products.features.updating_product.v1.events.domain.product_updated import (
    ProductUpdated,
)
from catalogs.products.models.product_color import ProductColor
from catalogs.products.models.product_image import ProductImage
from catalogs.products.models.product_status import ProductStatus
from catalogs.products.models.product_type import ProductType
from catalogs.products.models.value_objects import (
    Dimensions,
    Price,
    ProductDescription,
    ProductId,
    ProductInformation,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.products.rules import (
    BrandShouldExistRule,
    CategoryShouldExistRule,
    SupplierShouldExistRule,
)
from catalogs.shared.data.catalogs_migration_schema import SCHEMA
from catalogs.shared.data.column_types import enum_column
from catalogs.shared.exceptions import InvalidValueException
from catalogs.shared.value_objects import require_positive
from catalogs.suppliers.contracts import SupplierChecker
from catalogs.suppliers.models.value_objects import SupplierId
from platform_core.domain.aggregate import Aggregate
from platform_persistence_postgres.base import (
    PRICE_PRECISION,
    PRICE_SCALE,
    AuditMixin,
    Base,
    ColumnLength,
    VersionMixin,
)


class Product(VersionMixin, AuditMixin, Aggregate[int], Base):
    __tablename__ = "products"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    product_type: Mapped[ProductType] = mapped_column(enum_column(ProductType))
    status: Mapped[ProductStatus] = mapped_column(enum_column(ProductStatus))
    color: Mapped[ProductColor] = mapped_column(enum_column(ProductColor))
    size: Mapped[str] = mapped_column(String(ColumnLength.NORMAL))
    price: Mapped[Decimal] = mapped_column(Numeric(PRICE_PRECISION, PRICE_SCALE))
    info_title: Mapped[str] = mapped_column(String(ColumnLength.MEDIUM))
    info_content: Mapped[str] = mapped_column(Text)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    depth: Mapped[int] = mapped_column(Integer)
    available_stock: Mapped[int] = mapped_column(Integer)
    restock_threshold: Mapped[int] = mapped_column(Integer)
    max_stock_threshold: Mapped[int] = mapped_column(Integer)
    category_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.categories.id"), index=True
    )
    supplier_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(f"{SCHEMA}.suppliers.id"), index=True
    )
    brand_id: Mapped[int] = mapped_column(BigInteger, ForeignKey(f"{SCHEMA}.brands.id"), index=True)
    images: Mapped[list[ProductImage]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="ProductImage.id"
    )

    @property
    def stock(self) -> Stock:
        return Stock(self.available_stock, self.restock_threshold, self.max_stock_threshold)

    @property
    def dimensions(self) -> Dimensions:
        return Dimensions(self.width, self.height, self.depth)

    @property
    def product_information(self) -> ProductInformation:
        return ProductInformation(self.info_title, self.info_content)

    @classmethod
    async def create(  # noqa: PLR0913 - a product is created with all of its parts
        cls,
        *,
        product_id: ProductId,
        name: ProductName,
        price: Price,
        stock: Stock,
        size: ProductSize,
        color: ProductColor,
        product_type: ProductType,
        dimensions: Dimensions,
        information: ProductInformation,
        category_id: CategoryId,
        category_name: str,
        supplier_id: SupplierId,
        brand_id: BrandId,
        supplier_checker: SupplierChecker,
        brand_checker: BrandChecker,
        category_checker: CategoryChecker,
        description: ProductDescription | None = None,
        status: ProductStatus = ProductStatus.AVAILABLE,
        images: Sequence[ProductImage] = (),
    ) -> Self:
        await SupplierShouldExistRule(supplier_checker, supplier_id).check()
        await BrandShouldExistRule(brand_checker, brand_id).check()
        await CategoryShouldExistRule(category_checker, category_id).check()
        _require_single_main_image(images)

        product = cls(
            id=product_id.value,
            name=name.value,
            description=description.value if description else None,
            product_type=product_type,
            status=status,
            color=color,
            size=size.value,
            price=price.value,
            info_title=information.title,
            info_content=information.content,
            width=dimensions.width,
            height=dimensions.height,
            depth=dimensions.depth,
            available_stock=stock.available,
            restock_threshold=stock.restock_threshold,
            max_stock_threshold=stock.max_threshold,
            category_id=category_id.value,
            supplier_id=supplier_id.value,
            brand_id=brand_id.value,
            images=list(images),
        )
        product.add_domain_event(
            ProductCreated(
                product_id=product.id,
                name=product.name,
                description=product.description,
                price=product.price,
                size=product.size,
                color=product.color,
                status=product.status,
                product_type=product.product_type,
                category_id=product.category_id,
                category_name=category_name,
                supplier_id=product.supplier_id,
                brand_id=product.brand_id,
                available_stock=product.available_stock,
                restock_threshold=product.restock_threshold,
                max_stock_threshold=product.max_stock_threshold,
            )
        )
        return product

    def change_details(  # noqa: PLR0913 - mirrors the update request
        self,
        *,
        name: ProductName,
        status: ProductStatus,
        product_type: ProductType,
        size: ProductSize,
        color: ProductColor,
        dimensions: Dimensions,
        information: ProductInformation,
        description: ProductDescription | None = None,
    ) -> None:
        self.name = name.value
        self.status = status
        self.product_type = product_type
        self.size = size.value
        self.color = color
        self.width = dimensions.width
        self.height = dimensions.height
        self.depth = dimensions.depth
        self.info_title = information.title
        self.info_content = information.content
        self.description = description.value if description else None
        self.add_domain_event(
            ProductUpdated(product_id=self.id, name=self.name, status=self.status)
        )

    def activate(self) -> None:
        self.status = ProductStatus.AVAILABLE

    def deactivate(self) -> None:
        self.status = ProductStatus.UNAVAILABLE

    def change_price(self, price: Price) -> None:
        if self.price == price.value:
            return
        self.price = price.value
        self.add_domain_event(ProductPriceChanged(product_id=self.id, price=self.price))

    def debit_stock(self, quantity: int) -> int:
        """Removes `abs(quantity)` units and returns how many were removed."""
        requested = require_positive(abs(quantity), "quantity")
        stock = self.stock
        if stock.available < requested:
            raise InsufficientStockException(requested=requested, available=stock.available)
        self._set_stock(stock.with_available(stock.available - requested))
        self.add_domain_event(
            ProductStockDebited(
                product_id=self.id,
                debited_quantity=requested,
                available_stock=self.available_stock,
            )
        )
        if self.stock.at_or_below_restock_threshold:
            self.add_domain_event(
                ProductRestockThresholdReached(
                    product_id=self.id,
                    available_stock=self.available_stock,
                    restock_threshold=self.restock_threshold,
                )
            )
        return requested

    def replenish_stock(self, quantity: int) -> int:
        """Adds `quantity` units and returns how many were added."""
        if quantity <= 0:
            message = "'quantity' must be a whole number greater than zero."
            raise InvalidValueException(message)
        stock = self.stock
        self._set_stock(stock.with_available(stock.available + quantity))
        self.add_domain_event(
            ProductStockReplenished(
                product_id=self.id,
                replenished_quantity=quantity,
                available_stock=self.available_stock,
            )
        )
        return quantity

    def change_max_stock_threshold(self, max_threshold: int) -> None:
        self._set_stock(self.stock.with_max_threshold(max_threshold))
        self.add_domain_event(
            ProductMaxThresholdChanged(
                product_id=self.id, max_stock_threshold=self.max_stock_threshold
            )
        )

    def change_restock_threshold(self, restock_threshold: int) -> None:
        self._set_stock(self.stock.with_restock_threshold(restock_threshold))
        self.add_domain_event(
            ProductRestockThresholdChanged(
                product_id=self.id, restock_threshold=self.restock_threshold
            )
        )

    def change_stock_thresholds(self, *, restock_threshold: int, max_threshold: int) -> None:
        # Validated together: a restock threshold may rise above the stored maximum.
        previous = self.stock
        self._set_stock(Stock(previous.available, restock_threshold, max_threshold))
        if previous.max_threshold != max_threshold:
            self.add_domain_event(
                ProductMaxThresholdChanged(
                    product_id=self.id, max_stock_threshold=self.max_stock_threshold
                )
            )
        if previous.restock_threshold != restock_threshold:
            self.add_domain_event(
                ProductRestockThresholdChanged(
                    product_id=self.id, restock_threshold=self.restock_threshold
                )
            )

    async def change_brand(self, brand_id: BrandId, checker: BrandChecker) -> None:
        await BrandShouldExistRule(checker, brand_id).check()
        self.brand_id = brand_id.value
        self.add_domain_event(ProductBrandChanged(product_id=self.id, brand_id=self.brand_id))

    async def change_category(self, category_id: CategoryId, checker: CategoryChecker) -> None:
        await CategoryShouldExistRule(checker, category_id).check()
        self.category_id = category_id.value
        self.add_domain_event(
            ProductCategoryChanged(product_id=self.id, category_id=self.category_id)
        )

    async def change_supplier(self, supplier_id: SupplierId, checker: SupplierChecker) -> None:
        await SupplierShouldExistRule(checker, supplier_id).check()
        self.supplier_id = supplier_id.value
        self.add_domain_event(
            ProductSupplierChanged(product_id=self.id, supplier_id=self.supplier_id)
        )

    def add_images(self, images: Sequence[ProductImage]) -> None:
        """Appends `images`; at most one image of the product may be the main one."""
        _require_single_main_image([*self.images, *images])
        self.images.extend(images)

    def _set_stock(self, stock: Stock) -> None:
        self.available_stock = stock.available
        self.restock_threshold = stock.restock_threshold
        self.max_stock_threshold = stock.max_threshold


def _require_single_main_image(images: Sequence[ProductImage]) -> None:
    if sum(1 for image in images if image.is_main) > 1:
        message = "A product can have at most one main image."
        raise InvalidValueException(message)
