"""In-memory (L1) cache with per-entry expiry, LRU eviction and tag index."""

from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from time import monotonic


@dataclass(slots=True)
class _Entry:
    value: object
    expires_at: float
    tags: frozenset[str]


class LocalCache:
    """Single-event-loop cache; no locking is needed because operations never await."""

    def __init__(
        self, *, maximum_entries: int = 10_000, clock: Callable[[], float] = monotonic
    ) -> None:
        self._maximum_entries = maximum_entries
        self._clock = clock
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._keys_by_tag: dict[str, set[str]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, key: str) -> object | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if entry.expires_at <= self._clock():
            self.remove(key)
            return None
        self._entries.move_to_end(key)
        return entry.value

    def set(self, key: str, value: object, *, ttl_seconds: float, tags: Iterable[str] = ()) -> None:
        self.remove(key)
        entry = _Entry(value, self._clock() + ttl_seconds, frozenset(tags))
        self._entries[key] = entry
        for tag in entry.tags:
            self._keys_by_tag.setdefault(tag, set()).add(key)
        while len(self._entries) > self._maximum_entries:
            oldest = next(iter(self._entries))
            self.remove(oldest)

    def remove(self, key: str) -> None:
        entry = self._entries.pop(key, None)
        if entry is None:
            return
        for tag in entry.tags:
            keys = self._keys_by_tag.get(tag)
            if keys is not None:
                keys.discard(key)
                if not keys:
                    del self._keys_by_tag[tag]

    def remove_by_tags(self, tags: Iterable[str]) -> None:
        for tag in tags:
            for key in list(self._keys_by_tag.get(tag, ())):
                self.remove(key)

    def clear(self) -> None:
        self._entries.clear()
        self._keys_by_tag.clear()
