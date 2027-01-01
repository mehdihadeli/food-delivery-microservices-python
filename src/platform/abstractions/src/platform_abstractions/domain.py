"""Domain model contracts: entities, aggregates, business rules and capability markers."""

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from platform_abstractions.events import DomainEvent


class BusinessRule(ABC):
    """An invariant that must hold for an operation to proceed."""

    status: int = 400

    @property
    @abstractmethod
    def message(self) -> str:
        """Explains why the rule is broken."""

    @abstractmethod
    def is_broken(self) -> bool:
        """Returns True when the invariant is violated."""


class BusinessRuleWithException[TException: Exception](BusinessRule):
    """A rule that raises a specific exception instead of the generic rule violation."""

    @property
    @abstractmethod
    def exception(self) -> TException:
        """The exception to raise when the rule is broken."""


@runtime_checkable
class Identified[TId](Protocol):
    id: TId


@runtime_checkable
class Entity[TId](Identified[TId], Protocol):
    created: datetime
    created_by: str | None


@runtime_checkable
class AuditableEntity[TId](Entity[TId], Protocol):
    last_modified: datetime | None
    last_modified_by: str | None


@runtime_checkable
class SoftDeletable(Protocol):
    is_deleted: bool


@runtime_checkable
class Versioned(Protocol):
    """Optimistic-concurrency version bumped whenever an aggregate raises events."""

    original_version: int


@runtime_checkable
class AggregateBase(Protocol):
    def add_domain_event(self, domain_event: DomainEvent) -> None: ...

    def has_uncommitted_domain_events(self) -> bool: ...

    def get_uncommitted_domain_events(self) -> Sequence[DomainEvent]: ...

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]: ...

    def clear_domain_events(self) -> None: ...


@runtime_checkable
class EventSourcedAggregate[TId](Identified[TId], AggregateBase, Protocol):
    original_version: int
    current_version: int

    def fold(self, event: object) -> None: ...

    def load_from_history(self, history: Iterable[DomainEvent]) -> None: ...
