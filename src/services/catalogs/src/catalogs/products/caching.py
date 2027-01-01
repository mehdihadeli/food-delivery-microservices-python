"""Cache keys shared by product queries and the commands that change them."""

PRODUCT_CACHE_TAG = "products"


def product_cache_key(product_id: int) -> str:
    return f"products:{product_id}"
