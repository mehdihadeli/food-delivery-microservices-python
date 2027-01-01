"""Query contracts."""

from typing import Protocol


class Query[TResponse]:
    """A read-only request returning `TResponse`."""


class QueryBus(Protocol):
    async def send[TResponse](self, query: Query[TResponse]) -> TResponse: ...
