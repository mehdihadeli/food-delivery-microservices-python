from eshop.models.product import Product

PRODUCTS = (
    Product(
        id=1,
        name="Vegetarian tomato pizza",
        price_cents=1290,
        description="Tomato, mozzarella and basil.",
    ),
    Product(
        id=2,
        name="Chicken salad",
        price_cents=990,
        description="Grilled chicken, greens and lemon dressing.",
    ),
    Product(
        id=3,
        name="Cheese pizza",
        price_cents=1100,
        description="Four cheese blend on a thin crust.",
    ),
)
