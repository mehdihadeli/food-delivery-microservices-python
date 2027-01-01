"""Unit of work over a `MongoDbContext`: transactions and domain-event publishing."""

from collections.abc import Awaitable, Callable, Sequence
from logging import getLogger

from platform_abstractions.events import (
    AggregatesDomainEventsRequestStorage,
    DomainEvent,
    DomainEventPublisher,
)
from platform_persistence_mongo.context import MongoDbContext

logger = getLogger(__name__)


class MongoUnitOfWork:
    """Implements `UnitOfWork` for one context.

    Committing collects the events of the entities touched through repositories, publishes
    them, writes the queued commands (including those event handlers queued) and commits the
    transaction. Handlers therefore join the same transaction, like with the SQL unit of work.

    Args:
        context: The request-scoped context.
        storage: The request's domain-event buffer.
        publisher: Publishes events before the commit. None only collects them.
    """

    def __init__(
        self,
        context: MongoDbContext,
        storage: AggregatesDomainEventsRequestStorage,
        publisher: DomainEventPublisher | None = None,
    ) -> None:
        self._context = context
        self._storage = storage
        self._publisher = publisher

    @property
    def context(self) -> MongoDbContext:
        return self._context

    @property
    def has_active_transaction(self) -> bool:
        return self._context.has_active_transaction

    async def begin_transaction(self) -> None:
        """Starts a transaction; does nothing when one is already active."""
        await self._context.begin_transaction()

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        """Events queued on the touched aggregates plus those already in the buffer."""
        for entity in self._context.tracked:
            self._storage.add_events_from_aggregate(entity)
        return self._storage.dequeue_uncommitted_domain_events()

    async def commit(self) -> None:
        """Publishes the raised domain events, writes the queued changes and commits."""
        try:
            await self._publish_events()
            await self._context.save_changes()
            await self._context.commit_transaction()
        except BaseException:
            await self.rollback()
            raise

    async def rollback(self) -> None:
        self._storage.clear_domain_events()
        await self._context.rollback_transaction()

    async def execute_transactional[T](self, action: Callable[[], Awaitable[T]]) -> T:
        """Runs `action` in a transaction and commits, or rolls back when it raises.

        Inside an already active transaction the action simply runs and the outer owner
        decides the outcome. Transient server errors repeat the action, so it should only read
        and queue changes.
        """
        if self._context.has_active_transaction:
            return await action()

        async def run() -> T:
            self._storage.clear_domain_events()
            result = await action()
            await self._publish_events()
            return result

        try:
            return await self._context.execute_transactional(run)
        except BaseException:
            logger.debug("Transaction rolled back.")
            self._storage.clear_domain_events()
            raise

    async def _publish_events(self) -> None:
        events = self.dequeue_uncommitted_domain_events()
        if events and self._publisher is not None:
            await self._publisher.publish_many(events)
