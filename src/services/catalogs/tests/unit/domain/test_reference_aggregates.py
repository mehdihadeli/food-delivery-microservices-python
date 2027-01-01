"""Brand, Category and Supplier aggregates and the reference-existence rules."""

import pytest

from catalogs.brands.exceptions import BrandNotFoundException
from catalogs.brands.models import Brand
from catalogs.brands.models.value_objects import BrandId, BrandName
from catalogs.categories.exceptions import CategoryNotFoundException
from catalogs.categories.models import Category
from catalogs.categories.models.value_objects import (
    CategoryCode,
    CategoryDescription,
    CategoryId,
    CategoryImageUrl,
    CategoryName,
)
from catalogs.products.rules import (
    BrandShouldExistRule,
    CategoryShouldExistRule,
    SupplierShouldExistRule,
)
from catalogs.suppliers.exceptions import SupplierNotFoundException
from catalogs.suppliers.models import Supplier
from catalogs.suppliers.models.value_objects import SupplierId, SupplierName
from catalogs_testkit.checkers import InMemoryReferenceChecker

pytestmark = pytest.mark.unit


def should_create_brand_when_values_are_valid() -> None:
    brand = Brand.create(brand_id=BrandId(1), name=BrandName("Acme"))

    assert (brand.id, brand.name) == (1, "Acme")


def should_rename_brand_when_name_is_valid() -> None:
    brand = Brand.create(brand_id=BrandId(1), name=BrandName("Acme"))

    brand.rename(BrandName("Globex"))

    assert brand.name == "Globex"


def should_create_category_when_values_are_valid() -> None:
    category = Category.create(
        category_id=CategoryId(2),
        name=CategoryName("Drinks"),
        code=CategoryCode("DRK"),
        image_url=CategoryImageUrl("https://img.example/drinks.png"),
        description=CategoryDescription("Things to drink"),
    )

    assert (category.id, category.name, category.code) == (2, "Drinks", "DRK")
    assert category.description == "Things to drink"
    assert str(category) == "Drinks - DRK"


def should_update_category_details_when_values_are_valid() -> None:
    category = Category.create(
        category_id=CategoryId(2),
        name=CategoryName("Drinks"),
        code=CategoryCode("DRK"),
        image_url=CategoryImageUrl("https://img.example/drinks.png"),
    )

    category.update_details(
        name=CategoryName("Snacks"),
        code=CategoryCode("SNK"),
        image_url=CategoryImageUrl("https://img.example/snacks.png"),
        description=CategoryDescription("Crunchy"),
    )

    assert (category.name, category.code, category.description) == ("Snacks", "SNK", "Crunchy")
    assert category.image_url == "https://img.example/snacks.png"


def should_create_and_rename_supplier_when_values_are_valid() -> None:
    supplier = Supplier.create(supplier_id=SupplierId(3), name=SupplierName("Farm"))

    supplier.rename(SupplierName("Orchard"))

    assert (supplier.id, supplier.name) == (3, "Orchard")


async def should_pass_rules_when_references_exist() -> None:
    checker = InMemoryReferenceChecker(brand_ids={1}, category_ids={2}, supplier_ids={3})

    await BrandShouldExistRule(checker, BrandId(1)).check()
    await CategoryShouldExistRule(checker, CategoryId(2)).check()
    await SupplierShouldExistRule(checker, SupplierId(3)).check()


async def should_raise_not_found_when_reference_is_missing() -> None:
    checker = InMemoryReferenceChecker()

    with pytest.raises(BrandNotFoundException):
        await BrandShouldExistRule(checker, BrandId(1)).check()
    with pytest.raises(CategoryNotFoundException):
        await CategoryShouldExistRule(checker, CategoryId(2)).check()
    with pytest.raises(SupplierNotFoundException):
        await SupplierShouldExistRule(checker, SupplierId(3)).check()
