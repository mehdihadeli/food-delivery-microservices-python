"""Shared raw connection for read models (the Npgsql connection factory and SqlKata).

SQLAlchemy Core is the query builder: build a `select(...)` or `text(...)` statement and run it
through `query_all` / `query_one` for read models that bypass the ORM.
"""

import asyncio
from collections.abc import Mapping
from types import TracebackType
from typing import Any, Self

from sqlalchemy import Executable
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine


class ConnectionFactory:
    """Hands out one open connection and reopens it when it was closed."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._connection: AsyncConnection | None = None
        self._lock = asyncio.Lock()

    async def get_or_create_connection(self) -> AsyncConnection:
        async with self._lock:
            if self._connection is None or self._connection.closed:
                self._connection = await self._engine.connect()
            return self._connection

    async def close(self) -> None:
        async with self._lock:
            if self._connection is not None and not self._connection.closed:
                await self._connection.close()
            self._connection = None

    async def query_all(
        self, statement: Executable, parameters: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Runs a read statement and returns every row as a dict."""
        connection = await self.get_or_create_connection()
        result = await connection.execute(statement, parameters)
        return [dict(row) for row in result.mappings().all()]

    async def query_one(
        self, statement: Executable, parameters: Mapping[str, Any] | None = None
    ) -> dict[str, Any] | None:
        """Runs a read statement and returns the first row, or None."""
        connection = await self.get_or_create_connection()
        result = await connection.execute(statement, parameters)
        row = result.mappings().first()
        return dict(row) if row is not None else None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()
