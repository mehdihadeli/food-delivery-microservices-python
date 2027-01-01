import pytest

from platform_abstractions.caching import CacheSerializationType
from platform_caching import CacheOptions, cache_key, cache_key_for


class ProductQuery: ...


def should_join_parts_with_dash_when_building_key() -> None:
    assert cache_key("product", 5, "en") == "product-5-en"


def should_namespace_key_by_owner_type_when_building_owned_key() -> None:
    assert cache_key_for(ProductQuery, 5, "en") == "product_query:5-en"


def should_use_documented_defaults_when_nothing_is_configured() -> None:
    options = CacheOptions()

    assert options.expiration_minutes == 30
    assert options.local_expiration_minutes == 5
    assert options.maximum_payload_bytes == 1024 * 1024
    assert options.maximum_key_length == 1024
    assert options.serialization_type is CacheSerializationType.JSON
    assert options.default_cache_prefix == "ch_"
    assert options.redis.connection_url is None


def should_bind_nested_environment_variables_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CACHE_EXPIRATION_MINUTES", "10")
    monkeypatch.setenv("CACHE_SERIALIZATION_TYPE", "message_pack")
    monkeypatch.setenv("CACHE_REDIS__CONNECTION_URL", "redis://cache:6379/1")
    monkeypatch.setenv("CACHE_REDIS__DISABLE_TRACING", "true")

    options = CacheOptions()

    assert options.expiration.total_seconds() == 600
    assert options.serialization_type is CacheSerializationType.MESSAGE_PACK
    assert options.redis.connection_url is not None
    assert options.redis.connection_url.get_secret_value() == "redis://cache:6379/1"
    assert options.redis.disable_tracing is True
    assert "cache:6379" not in repr(options)
