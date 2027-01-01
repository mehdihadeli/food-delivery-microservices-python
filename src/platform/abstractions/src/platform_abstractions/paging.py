"""Paging contracts used by repositories and query handlers."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200


@dataclass(frozen=True, slots=True)
class PageRequest:
    """Page selection with optional Sieve-style filter and sort expressions.

    `filters` is a comma separated list of `name<operator>value` terms, e.g.
    `price>=10,name@=tea`. `sorts` is a comma separated list of property names where a
    leading `-` means descending, e.g. `-price,name`.
    """

    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE
    filters: str | None = None
    sorts: str | None = None

    def __post_init__(self) -> None:
        if self.page < 1:
            msg = "page must be greater than or equal to 1"
            raise ValueError(msg)
        if not 1 <= self.page_size <= MAX_PAGE_SIZE:
            msg = f"page_size must be between 1 and {MAX_PAGE_SIZE}"
            raise ValueError(msg)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


@dataclass(frozen=True, slots=True)
class PageList[T]:
    """One page of results plus the totals needed to render a pager."""

    items: Sequence[T] = field(default_factory=tuple)
    total_items: int = 0
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE

    @property
    def total_pages(self) -> int:
        return math.ceil(self.total_items / self.page_size) if self.total_items else 0

    @property
    def has_previous(self) -> bool:
        return self.page > 1

    @property
    def has_next(self) -> bool:
        return self.page < self.total_pages

    def map[TResult](self, mapper: Callable[[T], TResult]) -> "PageList[TResult]":
        return PageList(
            items=tuple(mapper(item) for item in self.items),
            total_items=self.total_items,
            page=self.page,
            page_size=self.page_size,
        )
