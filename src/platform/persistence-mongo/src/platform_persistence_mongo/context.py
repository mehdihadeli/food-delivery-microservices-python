"""Unit-of-work state for MongoDB: queued write commands, the session and the transaction.

MongoDB has no change tracker, so repositories queue their writes here and `save_changes` runs
them in order, inside the active transaction when there is one. This is the counterpart of the
.NET `MongoDbContext`.
"""

from collections.abc import Awaitable, Callable
from logging import getLogger
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

logger = getLogger(__name__)

type Command = Callable[[AsyncClientSession | None], Awaitable[None]]


class TransactionSupport:
    """Finds out once whether the server can run multi-document transactions.

    Transactions need a replica set member or a ``mongos`` router; a standalone ``mongod``
    rejects them. Share one instance across requests so the server is asked only once.
    """

    def __init__(self) -> None:
        self._supported: bool | None = None

    async def is_supported(self, database: AsyncDatabase[dict[str, Any]]) -> bool:
        if self._supported is None:
            hello = await database.command("hello")
            self._supported = "setName" in hello or hello.get("msg") == "isdbgrid"
            if not self._supported:
                logger.warning(
                    "MongoDB is a standalone server: running without transactions, so a "
                    "failure part way through a commit can leave partial changes."
                )
        return self._supported


class MongoDbContext:
    """Per-request database context.

    Args:
        client: The shared client, used to open sessions.
        database: The database holding the collections.
        transaction_support: Shared probe; a private one is created when omitted.
    """

    def __init__(
        self,
        client: AsyncMongoClient[dict[str, Any]],
        database: AsyncDatabase[dict[str, Any]],
        transaction_support: TransactionSupport | None = None,
    ) -> None:
        self._client = client
        self._database = database
        self._support = transaction_support or TransactionSupport()
        self._session: AsyncClientSession | None = None
        self._logical_transaction = False
        self._commands: list[Command] = []
        self._tracked: list[object] = []

    @property
    def database(self) -> AsyncDatabase[dict[str, Any]]:
        return self._database

    @property
    def session(self) -> AsyncClientSession | None:
        """The session of the active transaction, or None when reads and writes are standalone."""
        return self._session

    @property
    def has_active_transaction(self) -> bool:
        return self._logical_transaction or (
            self._session is not None and self._session.in_transaction
        )

    @property
    def pending_commands(self) -> int:
        return len(self._commands)

    @property
    def tracked(self) -> tuple[object, ...]:
        """Entities added or updated through repositories since the last commit."""
        return tuple(self._tracked)

    def get_collection(self, name: str) -> AsyncCollection[dict[str, Any]]:
        return self._database.get_collection(name)

    def add_command(self, command: Command) -> None:
        """Queues a write to run, in order, by `save_changes`."""
        self._commands.append(command)

    def track(self, entity: object) -> None:
        """Remembers an entity so its domain events are collected on commit."""
        if all(known is not entity for known in self._tracked):
            self._tracked.append(entity)

    async def begin_transaction(self) -> None:
        """Starts a transaction; does nothing when one is already active.

        On a standalone server there is nothing to start, and the commands simply run unwrapped.
        """
        if self.has_active_transaction:
            return
        if not await self._support.is_supported(self._database):
            self._logical_transaction = True
            return
        self._session = self._client.start_session()
        await self._session.start_transaction()

    async def save_changes(self) -> int:
        """Runs the queued commands in order and returns how many ran.

        The queue is emptied first, so a failing command is never run twice.
        """
        commands, self._commands = self._commands, []
        for command in commands:
            await command(self._session)
        return len(commands)

    async def commit_transaction(self) -> None:
        """Commits the active transaction and closes its session."""
        session = self._session
        try:
            if session is not None and session.in_transaction:
                await session.commit_transaction()
        finally:
            await self._close_session()

    async def rollback_transaction(self) -> None:
        """Aborts the active transaction and drops everything not yet written."""
        session = self._session
        try:
            if session is not None and session.in_transaction:
                await session.abort_transaction()
        finally:
            await self._close_session()
            self._commands.clear()
            self._tracked.clear()

    async def execute_transactional[T](self, action: Callable[[], Awaitable[T]]) -> T:
        """Runs `action` and the commands it queues in one transaction.

        The driver repeats the whole callback when the server reports a transient error, so
        `action` must not have effects other than reads and queued commands.
        """
        if self.has_active_transaction:
            return await action()
        if not await self._support.is_supported(self._database):
            return await self._run_unwrapped(action)

        session = self._client.start_session()
        self._session = session

        async def callback(_: AsyncClientSession) -> T:
            self._commands.clear()
            self._tracked.clear()
            result = await action()
            await self.save_changes()
            return result

        try:
            return await session.with_transaction(callback)
        except BaseException:
            self._commands.clear()
            self._tracked.clear()
            raise
        finally:
            await self._close_session()

    async def _run_unwrapped[T](self, action: Callable[[], Awaitable[T]]) -> T:
        self._logical_transaction = True
        try:
            result = await action()
            await self.save_changes()
        except BaseException:
            self._commands.clear()
            self._tracked.clear()
            raise
        finally:
            self._logical_transaction = False
            self._tracked.clear()
        return result

    async def _close_session(self) -> None:
        session, self._session = self._session, None
        self._logical_transaction = False
        self._tracked.clear()
        if session is not None:
            await session.end_session()
