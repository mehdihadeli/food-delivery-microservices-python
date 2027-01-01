"""Every generated aggregate is valid and ids are unique."""

import pytest

from catalogs.brands.models import Brand
from catalogs.categories.models import Category
from catalogs.products.models import Product
from catalogs.suppliers.models import Supplier
from catalogs_testkit.fakers import BrandFaker, CategoryFaker, ProductFaker, SupplierFaker

pytestmark = pytest.mark.unit

COUNT = 50


@pytest.mark.parametrize(
    ("faker", "aggregate_type"),
    [
        (BrandFaker(seed=1), Brand),
        (CategoryFaker(seed=1), Category),
        (SupplierFaker(seed=1), Supplier),
    ],
)
def should_generate_valid_aggregates_with_unique_ids_when_generating_many(
    faker: BrandFaker | CategoryFaker | SupplierFaker, aggregate_type: type
) -> None:
    aggregates = faker.generate_many(COUNT)

    assert all(isinstance(aggregate, aggregate_type) for aggregate in aggregates)
    assert len({aggregate.id for aggregate in aggregates}) == COUNT
    assert all(aggregate.name.strip() for aggregate in aggregates)


async def should_generate_valid_products_with_unique_ids_when_generating_many() -> None:
    products = await ProductFaker(seed=1).generate_many(COUNT)

    assert all(isinstance(product, Product) for product in products)
    assert len({product.id for product in products}) == COUNT
    assert all(10 <= product.available_stock <= 20 for product in products)
    assert all(1 <= product.category_id <= 3 for product in products)
    assert all(1 <= product.supplier_id <= 5 for product in products)
    assert all(1 <= product.brand_id <= 5 for product in products)
    assert all(product.get_uncommitted_domain_events() for product in products)


async def should_generate_same_products_when_seed_is_equal() -> None:
    first = await ProductFaker(seed=7).generate_many(5)
    second = await ProductFaker(seed=7).generate_many(5)

    assert [(p.name, p.price, p.category_id) for p in first] == [
        (p.name, p.price, p.category_id) for p in second
    ]
