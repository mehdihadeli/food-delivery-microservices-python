"""Cache key construction helpers."""

from platform_core.naming import underscore


def cache_key(*parts: object) -> str:
    """Joins parts with ``-``: ``cache_key("product", 5)`` -> ``"product-5"``."""
    return "-".join(str(part) for part in parts)


def cache_key_for(owner_type: type, *parts: object) -> str:
    """Namespaces a key by its owner type: ``"product_query:5"``."""
    return f"{underscore(owner_type)}:{cache_key(*parts)}"
