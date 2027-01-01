"""Persistence contracts: repositories, units of work and event stores."""

from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol

from platform_abstractions.domain import EventSourcedAggregate
from platform_abstractions.events import DomainEvent
from platform_abstractions.messages import StreamEventEnvelope
from platform_abstractions.paging import PageList, PageRequest
from platform_abstractions.specification import Specification


class Repository[TEntity, TId](Protocol):
    async def find_by_id(self, entity_id: TId) -> TEntity | None: ...

    async def find_one(self, specification: Specification[TEntity]) -> TEntity | None: ...

    async def find(self, specification: Specification[TEntity]) -> Sequence[TEntity]: ...

    async def get_all(self) -> Sequence[TEntity]: ...

    async def exists(self, specification: Specification[TEntity] | None = None) -> bool: ...

    async def count(self, specification: Specification[TEntity] | None = None) -> int: ...

    async def get_by_page_filter(
        self,
        request: PageRequest,
        specification: Specification[TEntity] | None = None,
    ) -> PageList[TEntity]: ...

    async def add(self, entity: TEntity) -> TEntity: ...

    async def add_range(self, entities: Iterable[TEntity]) -> None: ...

    async def update(self, entity: TEntity) -> TEntity: ...

    async def delete(self, entity: TEntity) -> None: ...

    async def delete_range(self, entities: Iterable[TEntity]) -> None: ...

    async def delete_by_id(self, entity_id: TId) -> None:
        """Deletes by id and raises `NotFoundException` when the entity does not exist."""
        ...


class UnitOfWork(Protocol):
    """Groups changes into one atomic commit and publishes the domain events they raised."""

    @property
    def has_active_transaction(self) -> bool: ...

    async def begin_transaction(self) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...

    async def execute_transactional[T](self, action: Callable[[], Awaitable[T]]) -> T: ...

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]: ...


class DataSeeder(Protocol):
    """Seeds reference or demo data once migrations have run."""

    async def seed_all(self) -> None: ...


@dataclass(frozen=True, slots=True)
class ExpectedStreamVersion:
    """Optimistic-concurrency expectation for an append: exact revision, none, or any."""

    value: int

    NO_STREAM: ClassVar["ExpectedStreamVersion"]
    ANY: ClassVar["ExpectedStreamVersion"]

    @classmethod
    def exact(cls, revision: int) -> "ExpectedStreamVersion":
        if revision < 0:
            msg = "revision must be >= 0"
            raise ValueError(msg)
        return cls(value=revision)


ExpectedStreamVersion.NO_STREAM = ExpectedStreamVersion(value=-1)
ExpectedStreamVersion.ANY = ExpectedStreamVersion(value=-2)


@dataclass(frozen=True, slots=True)
class AppendResult:
    next_expected_version: int
    log_position: int | None = None


class EventStore(Protocol):
    async def stream_exists(self, stream_id: str) -> bool: ...

    async def get_stream_events(
        self,
        stream_id: str,
        from_version: int = 0,
        max_count: int | None = None,
    ) -> Sequence[StreamEventEnvelope[object]]: ...

    async def append_events(
        self,
        stream_id: str,
        events: Sequence[StreamEventEnvelope[object]],
        expected_version: ExpectedStreamVersion = ExpectedStreamVersion.ANY,
    ) -> AppendResult: ...


class SubscriptionCheckpointRepository(Protocol):
    async def load(self, subscription_id: str) -> int | None: ...

    async def store(self, subscription_id: str, position: int) -> None: ...


class AggregateStore(Protocol):
    """Repository for event-sourced aggregates: rebuilds them from, and appends to, their stream."""

    async def get[TAggregate: EventSourcedAggregate[Any]](
        self, aggregate_type: type[TAggregate], aggregate_id: object
    ) -> TAggregate | None:
        """Returns the aggregate folded from its events, or `None` when it has no stream."""
        ...

    async def store(
        self,
        aggregate: EventSourcedAggregate[Any],
        expected_version: ExpectedStreamVersion | None = None,
    ) -> AppendResult:
        """Appends the aggregate's uncommitted events (expecting `original_version` by default)."""
        ...

    async def exists(
        self, aggregate_type: type[EventSourcedAggregate[Any]], aggregate_id: object
    ) -> bool: ...


class ReadProjection(Protocol):
    """Builds a read model from the events of a stream."""

    async def project(self, envelope: StreamEventEnvelope[object]) -> None: ...


class ReadProjectionPublisher(Protocol):
    """Hands a stream event to every registered `ReadProjection`."""

    async def publish(self, envelope: StreamEventEnvelope[object]) -> None: ...
