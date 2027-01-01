"""Shared fixtures: an in-memory fake of the async PyMongo API backed by mongomock."""

import copy
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, cast
from unittest.mock import AsyncMock

import mongomock
import pytest

from platform_abstractions.events import DomainEventPublisher
from platform_core.domain_events import AggregatesDomainEventsStorage
from platform_core.mediator import reset_mediator_registry
from platform_persistence_mongo.context import MongoDbContext, TransactionSupport
from platform_persistence_mongo.unit_of_work import MongoUnitOfWork

REPLICA_SET_HELLO: dict[str, Any] = {"setName": "rs0", "ok": 1.0}
STANDALONE_HELLO: dict[str, Any] = {"ok": 1.0}


class FakeCursor:
    def __init__(self, cursor: Any) -> None:
        self._cursor = cursor

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return list(self._cursor)[:length]


class FakeCollection:
    """The subset of `AsyncCollection` the package uses; records the session of each call."""

    def __init__(self, collection: Any, calls: list[tuple[str, Any]]) -> None:
        self._collection = collection
        self._calls = calls

    async def find_one(self, query: dict[str, Any], *, session: Any = None) -> Any:
        self._calls.append(("find_one", session))
        return self._collection.find_one(query)

    def find(
        self,
        query: dict[str, Any],
        *,
        sort: list[tuple[str, int]] | None = None,
        skip: int = 0,
        limit: int = 0,
        session: Any = None,
    ) -> FakeCursor:
        self._calls.append(("find", session))
        return FakeCursor(self._collection.find(query, sort=sort, skip=skip, limit=limit))

    async def count_documents(
        self,
        query: dict[str, Any],
        *,
        limit: int = 0,
        session: Any = None,
    ) -> int:
        self._calls.append(("count_documents", session))
        options = {"limit": limit} if limit else {}
        return self._collection.count_documents(query, **options)

    async def insert_one(self, document: dict[str, Any], *, session: Any = None) -> None:
        self._calls.append(("insert_one", session))
        self._collection.insert_one(copy.deepcopy(document))

    async def replace_one(
        self,
        query: dict[str, Any],
        document: dict[str, Any],
        *,
        session: Any = None,
    ) -> Any:
        self._calls.append(("replace_one", session))
        return self._collection.replace_one(query, copy.deepcopy(document))

    async def delete_many(self, query: dict[str, Any], *, session: Any = None) -> Any:
        self._calls.append(("delete_many", session))
        return self._collection.delete_many(query)


class FakeSession:
    """Mimics `AsyncClientSession`; `transient_failures` makes commits fail and be retried."""

    def __init__(
        self,
        transient_failures: int = 0,
        snapshot: Callable[[], Callable[[], None]] | None = None,
    ) -> None:
        self.in_transaction = False
        self._snapshot = snapshot
        self._restore: Callable[[], None] | None = None
        self.events: list[str] = []
        self.attempts = 0
        self._transient_failures = transient_failures

    async def start_transaction(self) -> None:
        self.in_transaction = True
        self.events.append("start")
        if self._snapshot is not None:
            self._restore = self._snapshot()

    async def commit_transaction(self) -> None:
        self.in_transaction = False
        self.events.append("commit")

    async def abort_transaction(self) -> None:
        self.in_transaction = False
        self.events.append("abort")
        if self._restore is not None:
            self._restore()  # a real abort discards the transaction's writes

    async def end_session(self) -> None:
        self.events.append("end")

    async def with_transaction[T](self, callback: Callable[["FakeSession"], Awaitable[T]]) -> T:
        while True:
            self.attempts += 1
            await self.start_transaction()
            try:
                result = await callback(self)
            except BaseException:
                await self.abort_transaction()
                raise
            if self._transient_failures > 0:
                self._transient_failures -= 1
                await self.abort_transaction()
                continue
            await self.commit_transaction()
            return result


@dataclass
class FakeMongo:
    """A fake client and database sharing one in-memory store."""

    hello: dict[str, Any]
    transient_failures: int = 0
    sessions: list[FakeSession] = field(default_factory=list)
    calls: list[tuple[str, Any]] = field(default_factory=list)
    hello_calls: int = 0
    store: Any = field(default_factory=lambda: mongomock.MongoClient().get_database("test"))

    # -- client surface
    def start_session(self) -> FakeSession:
        session = FakeSession(self.transient_failures, self._snapshot)
        self.sessions.append(session)
        return session

    def _snapshot(self) -> Callable[[], None]:
        saved = {
            name: [copy.deepcopy(doc) for doc in self.store.get_collection(name).find({})]
            for name in self.store.list_collection_names()
        }

        def restore() -> None:
            for name in self.store.list_collection_names():
                self.store.get_collection(name).delete_many({})
            for name, documents in saved.items():
                if documents:
                    self.store.get_collection(name).insert_many(documents)

        return restore

    # -- database surface
    def get_collection(self, name: str) -> FakeCollection:
        return FakeCollection(self.store.get_collection(name), self.calls)

    async def command(self, name: str) -> dict[str, Any]:
        assert name == "hello"
        self.hello_calls += 1
        return self.hello

    def collection_documents(self, name: str) -> list[dict[str, Any]]:
        return list(self.store.get_collection(name).find({}))


@pytest.fixture(autouse=True)
def clean_mediator_registry() -> Iterator[None]:
    reset_mediator_registry()
    yield
    reset_mediator_registry()


@pytest.fixture
def mongo() -> FakeMongo:
    """A replica set: transactions are available."""
    return FakeMongo(hello=REPLICA_SET_HELLO)


@pytest.fixture
def standalone_mongo() -> FakeMongo:
    """A standalone server: transactions are not available."""
    return FakeMongo(hello=STANDALONE_HELLO)


@pytest.fixture
def make_context() -> Callable[[FakeMongo], MongoDbContext]:
    def build(fake: FakeMongo) -> MongoDbContext:
        untyped = cast("Any", fake)
        return MongoDbContext(untyped, untyped, TransactionSupport())

    return build


@pytest.fixture
def context(
    mongo: FakeMongo, make_context: Callable[[FakeMongo], MongoDbContext]
) -> MongoDbContext:
    return make_context(mongo)


@pytest.fixture
def publisher() -> AsyncMock:
    return AsyncMock(spec=DomainEventPublisher)


@pytest.fixture
def storage() -> AggregatesDomainEventsStorage:
    return AggregatesDomainEventsStorage()


@pytest.fixture
def unit_of_work(
    context: MongoDbContext, storage: AggregatesDomainEventsStorage, publisher: AsyncMock
) -> MongoUnitOfWork:
    return MongoUnitOfWork(context, storage, publisher)
