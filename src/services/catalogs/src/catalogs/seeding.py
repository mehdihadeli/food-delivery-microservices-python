"""Explicit, opt-in sample data for local development and tests.

Rows use fixed ids so repeated runs are idempotent: a row whose id already exists is left
untouched. Seeding bypasses the domain factories on purpose, so no domain events or integration
events are published for sample data.
"""

from dataclasses import dataclass
from decimal import Decimal
from logging import getLogger

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from catalogs.brands.models import Brand
from catalogs.brands.models.value_objects import BrandId, BrandName
from catalogs.categories.models import Category
from catalogs.categories.models.value_objects import (
    CategoryCode,
    CategoryId,
    CategoryImageUrl,
    CategoryName,
)
from catalogs.products.models import Product, ProductView
from catalogs.products.models.product_color import ProductColor
from catalogs.products.models.product_status import ProductStatus
from catalogs.products.models.product_type import ProductType
from catalogs.suppliers.models import Supplier
from catalogs.suppliers.models.value_objects import SupplierId, SupplierName
from platform_persistence_postgres import PostgresOptions, create_engine

logger = getLogger(__name__)

NORTHWIND_BRAND_ID = 1
CONTOSO_BRAND_ID = 2
PANTRY_CATEGORY_ID = 1
HOUSEHOLD_CATEGORY_ID = 2
FABRIKAM_SUPPLIER_ID = 1
LITWARE_SUPPLIER_ID = 2
OATS_PRODUCT_ID = 1001
OLIVE_OIL_PRODUCT_ID = 1002
DISH_SOAP_PRODUCT_ID = 1003


@dataclass(frozen=True, slots=True)
class _SeedProduct:
    product_id: int
    name: str
    product_type: ProductType
    color: ProductColor
    size: str
    price: Decimal
    brand_id: int
    category_id: int
    supplier_id: int
    stock: int
    restock_threshold: int
    max_stock_threshold: int


SEED_PRODUCTS: tuple[_SeedProduct, ...] = (
    _SeedProduct(
        product_id=OATS_PRODUCT_ID,
        name="Rolled Oats 1kg",
        product_type=ProductType.FOOD,
        color=ProductColor.WHITE,
        size="1kg",
        price=Decimal("4.50"),
        brand_id=NORTHWIND_BRAND_ID,
        category_id=PANTRY_CATEGORY_ID,
        supplier_id=FABRIKAM_SUPPLIER_ID,
        stock=120,
        restock_threshold=20,
        max_stock_threshold=300,
    ),
    _SeedProduct(
        product_id=OLIVE_OIL_PRODUCT_ID,
        name="Olive Oil 500ml",
        product_type=ProductType.FOOD,
        color=ProductColor.YELLOW,
        size="500ml",
        price=Decimal("7.25"),
        brand_id=CONTOSO_BRAND_ID,
        category_id=PANTRY_CATEGORY_ID,
        supplier_id=FABRIKAM_SUPPLIER_ID,
        stock=60,
        restock_threshold=10,
        max_stock_threshold=200,
    ),
    _SeedProduct(
        product_id=DISH_SOAP_PRODUCT_ID,
        name="Dish Soap 750ml",
        product_type=ProductType.GROCERY_PRODUCT,
        color=ProductColor.BLUE,
        size="750ml",
        price=Decimal("2.99"),
        brand_id=NORTHWIND_BRAND_ID,
        category_id=HOUSEHOLD_CATEGORY_ID,
        supplier_id=LITWARE_SUPPLIER_ID,
        stock=80,
        restock_threshold=15,
        max_stock_threshold=150,
    ),
)


async def _add_if_missing[T](session: AsyncSession, model: type[T], row_id: int, row: T) -> bool:
    """Adds the row unless one with the same primary key exists; returns whether it was added."""
    if await session.get(model, row_id) is not None:
        return False
    session.add(row)
    await session.flush()
    return True


async def _seed_brands_categories_suppliers(session: AsyncSession) -> int:
    inserted = 0
    brands = {
        NORTHWIND_BRAND_ID: "Northwind",
        CONTOSO_BRAND_ID: "Contoso",
    }
    for brand_id, name in brands.items():
        brand = Brand.create(brand_id=BrandId(brand_id), name=BrandName(name))
        inserted += await _add_if_missing(session, Brand, brand_id, brand)

    categories = {
        PANTRY_CATEGORY_ID: ("Pantry", "pantry"),
        HOUSEHOLD_CATEGORY_ID: ("Household", "household"),
    }
    for category_id, (name, code) in categories.items():
        category = Category.create(
            category_id=CategoryId(category_id),
            name=CategoryName(name),
            code=CategoryCode(code),
            image_url=CategoryImageUrl(f"/images/categories/{code}.png"),
        )
        inserted += await _add_if_missing(session, Category, category_id, category)

    suppliers = {
        FABRIKAM_SUPPLIER_ID: "Fabrikam Wholesale",
        LITWARE_SUPPLIER_ID: "Litware Supply",
    }
    for supplier_id, name in suppliers.items():
        supplier = Supplier.create(supplier_id=SupplierId(supplier_id), name=SupplierName(name))
        inserted += await _add_if_missing(session, Supplier, supplier_id, supplier)
    return inserted


async def _seed_products(session: AsyncSession) -> int:
    """Inserts each product together with its read-model row, so both commit or neither does."""
    names = await _reference_names(session)
    inserted = 0
    for seed in SEED_PRODUCTS:
        if await session.get(Product, seed.product_id) is not None:
            continue
        product = Product(
            id=seed.product_id,
            name=seed.name,
            description=None,
            product_type=seed.product_type,
            status=ProductStatus.AVAILABLE,
            color=seed.color,
            size=seed.size,
            price=seed.price,
            info_title="About this product",
            info_content="Sample product for local development and tests.",
            width=10,
            height=20,
            depth=30,
            available_stock=seed.stock,
            restock_threshold=seed.restock_threshold,
            max_stock_threshold=seed.max_stock_threshold,
            category_id=seed.category_id,
            supplier_id=seed.supplier_id,
            brand_id=seed.brand_id,
            images=[],
        )
        view = ProductView(
            product_id=seed.product_id,
            product_name=seed.name,
            category_id=seed.category_id,
            category_name=names.categories[seed.category_id],
            supplier_id=seed.supplier_id,
            supplier_name=names.suppliers[seed.supplier_id],
            brand_id=seed.brand_id,
            brand_name=names.brands[seed.brand_id],
        )
        session.add_all([product, view])
        await session.flush()
        inserted += 1
    return inserted


@dataclass(frozen=True, slots=True)
class _ReferenceNames:
    brands: dict[int, str]
    categories: dict[int, str]
    suppliers: dict[int, str]


async def _reference_names(session: AsyncSession) -> _ReferenceNames:
    """Reads the names that the product read model denormalises, after the references exist.

    Reading from the database (rather than the in-memory seed values) keeps read-model names
    correct when a reference row was inserted by an earlier run with different text.
    """
    brands: dict[int, str] = {}
    for brand_id in (NORTHWIND_BRAND_ID, CONTOSO_BRAND_ID):
        brand = await session.get(Brand, brand_id)
        if brand is not None:
            brands[brand_id] = brand.name

    categories: dict[int, str] = {}
    for category_id in (PANTRY_CATEGORY_ID, HOUSEHOLD_CATEGORY_ID):
        category = await session.get(Category, category_id)
        if category is not None:
            categories[category_id] = category.name

    suppliers: dict[int, str] = {}
    for supplier_id in (FABRIKAM_SUPPLIER_ID, LITWARE_SUPPLIER_ID):
        supplier = await session.get(Supplier, supplier_id)
        if supplier is not None:
            suppliers[supplier_id] = supplier.name

    return _ReferenceNames(brands=brands, categories=categories, suppliers=suppliers)


async def seed_database(options: PostgresOptions) -> int:
    """Inserts the missing sample rows in one transaction and returns how many were inserted."""
    engine = create_engine(options)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions.begin() as session:
            inserted = await _seed_brands_categories_suppliers(session)
            inserted += await _seed_products(session)
    finally:
        await engine.dispose()
    logger.info("Seeded %d sample rows", inserted)
    return inserted
