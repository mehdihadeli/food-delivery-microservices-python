from platform_caching import LocalCache


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def should_return_value_when_entry_is_fresh() -> None:
    cache = LocalCache()

    cache.set("k", "v", ttl_seconds=10)

    assert cache.get("k") == "v"
    assert len(cache) == 1


def should_return_none_and_evict_when_entry_expired() -> None:
    clock = FakeClock()
    cache = LocalCache(clock=clock)
    cache.set("k", "v", ttl_seconds=5)

    clock.now += 5

    assert cache.get("k") is None
    assert len(cache) == 0


def should_evict_least_recently_used_when_capacity_exceeded() -> None:
    cache = LocalCache(maximum_entries=2)
    cache.set("a", 1, ttl_seconds=10)
    cache.set("b", 2, ttl_seconds=10)
    cache.get("a")

    cache.set("c", 3, ttl_seconds=10)

    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3


def should_remove_all_tagged_entries_when_removing_by_tag() -> None:
    cache = LocalCache()
    cache.set("a", 1, ttl_seconds=10, tags=["t1"])
    cache.set("b", 2, ttl_seconds=10, tags=["t1", "t2"])
    cache.set("c", 3, ttl_seconds=10, tags=["t2"])

    cache.remove_by_tags(["t1"])

    assert (cache.get("a"), cache.get("b"), cache.get("c")) == (None, None, 3)


def should_replace_tags_when_key_is_overwritten() -> None:
    cache = LocalCache()
    cache.set("a", 1, ttl_seconds=10, tags=["old"])
    cache.set("a", 2, ttl_seconds=10, tags=["new"])

    cache.remove_by_tags(["old"])

    assert cache.get("a") == 2


def should_ignore_missing_key_when_removing() -> None:
    cache = LocalCache()

    cache.remove("missing")
    cache.clear()

    assert len(cache) == 0
