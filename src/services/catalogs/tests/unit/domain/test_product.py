"""Product aggregate behaviors, events and the fixes over the .NET reference."""

from collections.abc import Awaitable, Callable
from decimal import Decimal

import pytest

from catalogs.brands.exceptions import BrandNotFoundException
from catalogs.brands.models.value_objects import BrandId
from catalogs.categories.exceptions import CategoryNotFoundException
from catalogs.categories.models.value_objects import CategoryId
from catalogs.products.exceptions import (
    InsufficientStockException,
    MaxStockThresholdReachedException,
)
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
    ProductId,
    ProductInformation,
    ProductName,
    ProductSize,
    Stock,
)
from catalogs.shared.exceptions import InvalidValueException
from catalogs.suppliers.exceptions import SupplierNotFoundException
from catalogs.suppliers.models.value_objects import SupplierId
from catalogs_testkit.checkers import InMemoryReferenceChecker

pytestmark = pytest.mark.unit

ProductFactory = Callable[..., Awaitable[Product]]

# The ids registered by the `checker` fixture in conftest.py.
BRAND_ID = 11
CATEGORY_ID = 12
SUPPLIER_ID = 13


def _event_types(product: Product) -> list[type]:
    return [type(event) for event in product.get_uncommitted_domain_events()]


async def should_raise_created_event_when_product_is_created(
    make_product: ProductFactory,
) -> None:
    product = await make_product(clear_events=False)

    assert _event_types(product) == [ProductCreated]
    assert product.stock == Stock(available=10, restock_threshold=3, max_threshold=20)
    assert product.price == Decimal("9.50")
    assert (product.brand_id, product.category_id, product.supplier_id) == (
        BRAND_ID,
        CATEGORY_ID,
        SUPPLIER_ID,
    )


@pytest.mark.parametrize(
    ("missing", "error"),
    [
        ("brand_ids", BrandNotFoundException),
        ("category_ids", CategoryNotFoundException),
        ("supplier_ids", SupplierNotFoundException),
    ],
)
async def should_fail_without_event_when_reference_does_not_exist(
    missing: str, error: type[Exception]
) -> None:
    ids = {"brand_ids": {BRAND_ID}, "category_ids": {CATEGORY_ID}, "supplier_ids": {SUPPLIER_ID}}
    ids[missing] = set()
    checker = InMemoryReferenceChecker(**ids)

    with pytest.raises(error) as raised:
        await Product.create(
            product_id=ProductId(1),
            name=ProductName("Tea"),
            price=Price(Decimal(5)),
            stock=Stock(available=1, restock_threshold=1, max_threshold=5),
            product_type=ProductType.FOOD,
            color=ProductColor.RED,
            size=ProductSize("M"),
            dimensions=Dimensions(width=1, height=1, depth=1),
            information=ProductInformation(title="Tea", content="Leaf"),
            category_id=CategoryId(CATEGORY_ID),
            category_name="Beverages",
            supplier_id=SupplierId(SUPPLIER_ID),
            brand_id=BrandId(BRAND_ID),
            supplier_checker=checker,
            brand_checker=checker,
            category_checker=checker,
        )

    assert str(raised.value)


async def should_raise_updated_event_when_details_change(make_product: ProductFactory) -> None:
    product = await make_product()

    product.change_details(
        name=ProductName("Black tea"),
        status=ProductStatus.UNAVAILABLE,
        product_type=ProductType.GROCERY_PRODUCT,
        size=ProductSize("L"),
        color=ProductColor.BLACK,
        dimensions=Dimensions(width=4, height=5, depth=6),
        information=ProductInformation(title="Black", content="Strong"),
    )

    assert _event_types(product) == [ProductUpdated]
    assert (product.name, product.status, product.size) == (
        "Black tea",
        ProductStatus.UNAVAILABLE,
        "L",
    )
    assert product.dimensions == Dimensions(width=4, height=5, depth=6)
    assert product.product_information == ProductInformation(title="Black", content="Strong")


async def should_raise_price_event_when_price_changes(make_product: ProductFactory) -> None:
    product = await make_product()

    product.change_price(Price(Decimal("12.00")))

    assert product.price == Decimal("12.00")
    assert _event_types(product) == [ProductPriceChanged]


async def should_raise_no_event_when_price_is_unchanged(make_product: ProductFactory) -> None:
    product = await make_product()

    product.change_price(Price(Decimal("9.50")))

    assert _event_types(product) == []


async def should_reduce_stock_and_raise_debited_event_when_debiting(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    removed = product.debit_stock(-2)

    assert removed == 2
    assert product.available_stock == 8
    assert _event_types(product) == [ProductStockDebited]


async def should_raise_only_debited_event_when_debit_stays_above_restock_threshold(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    product.debit_stock(2)

    assert product.available_stock == 8
    assert product.available_stock > product.restock_threshold
    assert _event_types(product) == [ProductStockDebited]


async def should_raise_both_events_when_debit_reaches_restock_threshold(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    product.debit_stock(7)

    assert product.available_stock == 3
    assert _event_types(product) == [ProductStockDebited, ProductRestockThresholdReached]


async def should_fail_and_keep_stock_when_debit_exceeds_available(
    make_product: ProductFactory,
) -> None:
    product = await make_product(stock=Stock(available=3, restock_threshold=1, max_threshold=20))

    with pytest.raises(InsufficientStockException):
        product.debit_stock(5)

    assert product.available_stock == 3
    assert _event_types(product) == []


async def should_reach_zero_stock_when_last_units_are_debited(
    make_product: ProductFactory,
) -> None:
    product = await make_product(stock=Stock(available=3, restock_threshold=1, max_threshold=20))

    product.debit_stock(3)

    assert product.available_stock == 0
    assert _event_types(product) == [ProductStockDebited, ProductRestockThresholdReached]


async def should_reject_debit_when_quantity_is_zero(make_product: ProductFactory) -> None:
    product = await make_product()

    with pytest.raises(InvalidValueException):
        product.debit_stock(0)


async def should_increase_stock_and_raise_event_when_replenishing(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    added = product.replenish_stock(5)

    assert added == 5
    assert product.available_stock == 15
    assert _event_types(product) == [ProductStockReplenished]


async def should_fail_and_keep_stock_when_replenish_exceeds_maximum(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    with pytest.raises(MaxStockThresholdReachedException):
        product.replenish_stock(11)

    assert product.available_stock == 10
    assert _event_types(product) == []


@pytest.mark.parametrize("quantity", [0, -1])
async def should_reject_replenish_when_quantity_is_not_positive(
    make_product: ProductFactory, quantity: int
) -> None:
    product = await make_product()

    with pytest.raises(InvalidValueException):
        product.replenish_stock(quantity)


async def should_store_new_value_when_max_threshold_changes(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    product.change_max_stock_threshold(40)

    assert product.max_stock_threshold == 40
    assert _event_types(product) == [ProductMaxThresholdChanged]


async def should_reject_max_threshold_when_below_available_stock(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    with pytest.raises(MaxStockThresholdReachedException):
        product.change_max_stock_threshold(5)

    assert product.max_stock_threshold == 20


async def should_store_new_value_when_restock_threshold_changes(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    product.change_restock_threshold(6)

    assert product.restock_threshold == 6
    assert _event_types(product) == [ProductRestockThresholdChanged]


async def should_reject_restock_threshold_when_above_maximum(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    with pytest.raises(InvalidValueException):
        product.change_restock_threshold(21)


async def should_raise_both_threshold_events_when_both_thresholds_change(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    product.change_stock_thresholds(restock_threshold=6, max_threshold=40)

    assert (product.restock_threshold, product.max_stock_threshold) == (6, 40)
    assert _event_types(product) == [ProductMaxThresholdChanged, ProductRestockThresholdChanged]


async def should_raise_no_threshold_event_when_thresholds_are_unchanged(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    product.change_stock_thresholds(restock_threshold=3, max_threshold=20)

    assert _event_types(product) == []


async def should_change_references_and_raise_events_when_targets_exist(
    make_product: ProductFactory, checker: InMemoryReferenceChecker
) -> None:
    product = await make_product()

    await product.change_brand(BrandId(21), checker)
    await product.change_category(CategoryId(22), checker)
    await product.change_supplier(SupplierId(23), checker)

    assert (product.brand_id, product.category_id, product.supplier_id) == (21, 22, 23)
    assert _event_types(product) == [
        ProductBrandChanged,
        ProductCategoryChanged,
        ProductSupplierChanged,
    ]


async def should_keep_reference_when_target_does_not_exist(
    make_product: ProductFactory, checker: InMemoryReferenceChecker
) -> None:
    product = await make_product()

    with pytest.raises(BrandNotFoundException):
        await product.change_brand(BrandId(99), checker)
    with pytest.raises(CategoryNotFoundException):
        await product.change_category(CategoryId(99), checker)
    with pytest.raises(SupplierNotFoundException):
        await product.change_supplier(SupplierId(99), checker)

    assert (product.brand_id, product.category_id, product.supplier_id) == (
        BRAND_ID,
        CATEGORY_ID,
        SUPPLIER_ID,
    )
    assert _event_types(product) == []


async def should_append_images_when_adding_to_product_with_images(
    make_product: ProductFactory,
) -> None:
    first = ProductImage.create(image_url=ImageUrl("https://img/1.png"), is_main=True)
    product = await make_product(images=[first])

    second = ProductImage.create(image_url=ImageUrl("https://img/2.png"))
    product.add_images([second])

    assert product.images == [first, second]


async def should_reject_images_when_more_than_one_is_main(make_product: ProductFactory) -> None:
    first = ProductImage.create(image_url=ImageUrl("https://img/1.png"), is_main=True)
    product = await make_product(images=[first])

    with pytest.raises(InvalidValueException):
        product.add_images(
            [ProductImage.create(image_url=ImageUrl("https://img/2.png"), is_main=True)]
        )

    assert product.images == [first]


async def should_toggle_status_when_activating_and_deactivating(
    make_product: ProductFactory,
) -> None:
    product = await make_product()

    product.deactivate()
    assert product.status == ProductStatus.UNAVAILABLE
    product.activate()
    assert product.status == ProductStatus.AVAILABLE
