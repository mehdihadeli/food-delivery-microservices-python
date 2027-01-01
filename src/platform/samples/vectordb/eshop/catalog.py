"""Demo product catalog and the name lookup used to hydrate search hits."""

from uuid import UUID

from eshop.models.product import Product

PRODUCTS = (
    Product(
        id=1, name="Vegetarian tomato pizza", price_cents=1290, description="Tomato and basil."
    ),
    Product(id=2, name="Chicken salad", price_cents=990, description="Grilled chicken and greens."),
    Product(id=3, name="Cheese pizza", price_cents=1100, description="Four cheese blend."),
)

PRODUCT_NAMES: dict[UUID, str] = {UUID(int=product.id): product.name for product in PRODUCTS}


async def load_name(item_id: UUID) -> str | None:
    return PRODUCT_NAMES.get(item_id)
