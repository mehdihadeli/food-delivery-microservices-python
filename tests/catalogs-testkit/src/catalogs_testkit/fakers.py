"""Fakers that build valid Catalogs aggregates through their factory methods.

Each faker numbers its aggregates from 1, so ids are unique per faker instance. The value
ranges follow the .NET reference fakers.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import count

from faker import Faker

from catalogs.brands.models import Brand
from catalogs.brands.models.value_objects import BrandId, BrandName
from catalogs.categories.models import Category
from catalogs.categories.models.value_objects import (
    CategoryCode,
    CategoryDescription,
    CategoryId,
    CategoryImageUrl,
    CategoryName,
)
from catalogs.products.models import Product, ProductColor, ProductStatus, ProductType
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
from catalogs.suppliers.models import Supplier
from catalogs.suppliers.models.value_objects import SupplierId, SupplierName
from catalogs_testkit.checkers import InMemoryReferenceChecker

CATEGORY_NAMES = ("Beverages", "Bakery", "Dairy", "Produce", "Snacks", "Frozen")
PRICES = (Decimal(100), Decimal(200), Decimal(500))
SIZES = ("S", "M", "L")


def _faker(seed: int | None) -> Faker:
    faker = Faker()
    if seed is not None:
        faker.seed_instance(seed)
    return faker


@dataclass
class BrandFaker:
    seed: int | None = None
    _faker: Faker = field(init=False)
    _ids: Iterator[int] = field(init=False, default_factory=lambda: count(1))

    def __post_init__(self) -> None:
        self._faker = _faker(self.seed)

    def generate(self) -> Brand:
        return Brand.create(
            brand_id=BrandId(next(self._ids)), name=BrandName(self._faker.company())
        )

    def generate_many(self, size: int) -> list[Brand]:
        return [self.generate() for _ in range(size)]


@dataclass
class SupplierFaker:
    seed: int | None = None
    _faker: Faker = field(init=False)
    _ids: Iterator[int] = field(init=False, default_factory=lambda: count(1))

    def __post_init__(self) -> None:
        self._faker = _faker(self.seed)

    def generate(self) -> Supplier:
        return Supplier.create(
            supplier_id=SupplierId(next(self._ids)), name=SupplierName(self._faker.name())
        )

    def generate_many(self, size: int) -> list[Supplier]:
        return [self.generate() for _ in range(size)]


@dataclass
class CategoryFaker:
    seed: int | None = None
    _faker: Faker = field(init=False)
    _ids: Iterator[int] = field(init=False, default_factory=lambda: count(1))

    def __post_init__(self) -> None:
        self._faker = _faker(self.seed)

    def generate(self) -> Category:
        return Category.create(
            category_id=CategoryId(next(self._ids)),
            name=CategoryName(self._faker.random_element(CATEGORY_NAMES)),
            code=CategoryCode(str(self._faker.random_int(1000, 5000))),
            image_url=CategoryImageUrl(self._faker.url()),
            description=CategoryDescription(self._faker.sentence()),
        )

    def generate_many(self, size: int) -> list[Category]:
        return [self.generate() for _ in range(size)]


@dataclass
class ProductFaker:
    """Builds products that reference ids drawn from the given inclusive ranges."""

    seed: int | None = None
    category_ids: tuple[int, int] = (1, 3)
    supplier_ids: tuple[int, int] = (1, 5)
    brand_ids: tuple[int, int] = (1, 5)
    _faker: Faker = field(init=False)
    _ids: Iterator[int] = field(init=False, default_factory=lambda: count(1))
    _checker: InMemoryReferenceChecker = field(init=False)

    def __post_init__(self) -> None:
        self._faker = _faker(self.seed)
        self._checker = InMemoryReferenceChecker(
            brand_ids=set(range(self.brand_ids[0], self.brand_ids[1] + 1)),
            category_ids=set(range(self.category_ids[0], self.category_ids[1] + 1)),
            supplier_ids=set(range(self.supplier_ids[0], self.supplier_ids[1] + 1)),
        )

    async def generate(self) -> Product:
        faker = self._faker
        return await Product.create(
            product_id=ProductId(next(self._ids)),
            name=ProductName(faker.catch_phrase()),
            information=ProductInformation(title=faker.catch_phrase(), content=faker.sentence()),
            stock=Stock(available=faker.random_int(10, 20), restock_threshold=5, max_threshold=20),
            status=faker.random_element(list(ProductStatus)),
            product_type=faker.random_element(list(ProductType)),
            dimensions=Dimensions(
                width=faker.random_int(10, 50),
                height=faker.random_int(10, 50),
                depth=faker.random_int(10, 50),
            ),
            size=ProductSize(faker.random_element(SIZES)),
            color=faker.random_element(list(ProductColor)),
            description=ProductDescription(faker.sentence()),
            price=Price(faker.random_element(PRICES)),
            category_id=CategoryId(faker.random_int(*self.category_ids)),
            category_name=faker.word(),
            supplier_id=SupplierId(faker.random_int(*self.supplier_ids)),
            brand_id=BrandId(faker.random_int(*self.brand_ids)),
            supplier_checker=self._checker,
            brand_checker=self._checker,
            category_checker=self._checker,
        )

    async def generate_many(self, size: int) -> list[Product]:
        return [await self.generate() for _ in range(size)]
