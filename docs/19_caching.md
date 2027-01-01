# Caching

The `platform-caching` workspace package provides an in-process `LocalCache`,
a `RedisCacheStore`, a two-level `HybridCacheService`, Redis pub/sub, and
distributed locks. Applications opt in by declaring it as a workspace
dependency; the catalogs API does not use caching by default.

Values must be JSON serializable. A missing key returns `None`, which is also
the result of retrieving a cached JSON `null`. The default TTL is 300 seconds;
pass `ttl` to a factory to change it, or to `set` for an individual value.

```python
from platform_caching import LocalCache

cache = LocalCache(maximum_entries=10_000)
cache.set("product:42", {"name": "Apple"}, ttl_seconds=300)
product = cache.get("product:42")
assert product == {"name": "Apple"}
```

`LocalCache` is single-event-loop only: its operations never await, so no
locking is needed. It evicts the least recently used entry once
`maximum_entries` is reached. Entries can carry `tags` for group invalidation.

For Redis, wrap a `redis.asyncio.Redis` client in `RedisCacheStore(client,
key_prefix=...)`. Build the client from the consuming application's settings
or secrets, not source code, and store passwords in `SecretStr` settings.
Redis errors propagate to the caller; the package does not silently replace
Redis with an in-memory cache.

Cache contents are disposable; do not treat them as the source of truth.

## Differences from .NET HybridCache

.NET HybridCache layers an in-process L1 memory cache over an L2 distributed
cache and provides stampede protection. This package does not. It has no
built-in L1+L2 layering or stampede protection, so callers choose either the
memory cache or the Redis cache per factory. Add request coalescing in the
caller if concurrent misses for the same key are a concern.
