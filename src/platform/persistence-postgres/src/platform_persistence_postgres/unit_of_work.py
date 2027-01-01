"""Unit of work over an async session: transactions, event publishing and retries."""

from collections.abc import Awaitable, Callable, Sequence
from logging import getLogger

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from platform_abstractions.events import (
    AggregatesDomainEventsRequestStorage,
    DomainEvent,
    DomainEventPublisher,
)
from platform_core.exceptions import ConflictException
from platform_persistence_postgres.retry import retry_on_transient

logger = getLogger(__name__)


class SessionDomainEventContext:
    """`DomainEventContext` that reads events still queued on aggregates tracked by a session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        events: list[DomainEvent] = []
        for instance in list(self._session.sync_session.identity_map.values()):
            dequeue = getattr(instance, "dequeue_uncommitted_domain_events", None)
            if callable(dequeue):
                events.extend(dequeue())
        return tuple(events)


class SqlAlchemyUnitOfWork:
    """Implements `UnitOfWork` for one session.

    Committing flushes pending changes (which lets the interceptors collect aggregate events),
    publishes the collected events, and then commits the transaction, so handlers reacting to
    the events join the same transaction.

    Args:
        session: The request-scoped session.
        storage: The request's domain-event buffer the interceptors fill.
        publisher: Publishes events before the commit. None only collects them.
        retry_attempts: Attempts for `execute_transactional` on transient failures.
        retry_max_delay_seconds: Upper bound of the backoff between attempts.
    """

    def __init__(
        self,
        session: AsyncSession,
        storage: AggregatesDomainEventsRequestStorage,
        publisher: DomainEventPublisher | None = None,
        *,
        retry_attempts: int = 5,
        retry_max_delay_seconds: float = 10,
    ) -> None:
        self._session = session
        self._storage = storage
        self._publisher = publisher
        self._context = SessionDomainEventContext(session)
        self._retry_attempts = retry_attempts
        self._retry_max_delay_seconds = retry_max_delay_seconds

    @property
    def session(self) -> AsyncSession:
        return self._session

    @property
    def has_active_transaction(self) -> bool:
        return self._session.in_transaction()

    async def begin_transaction(self) -> None:
        """Starts a transaction; does nothing when one is already active."""
        if not self._session.in_transaction():
            await self._session.begin()

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        """Events collected by the interceptors, else those still queued on tracked aggregates."""
        events = self._storage.dequeue_uncommitted_domain_events()
        if events:
            return events
        return self._context.dequeue_uncommitted_domain_events()

    async def commit(self) -> None:
        """Flushes, publishes the raised domain events and commits.

        Raises:
            ConflictException: When another writer changed an aggregate in the meantime.
        """
        try:
            await self._session.flush()
            events = self.dequeue_uncommitted_domain_events()
            if events and self._publisher is not None:
                await self._publisher.publish_many(events)
            await self._session.commit()
        except StaleDataError as error:
            await self._session.rollback()
            message = "The data was modified by another process. Reload it and try again."
            raise ConflictException(message, cause=error) from error
        except BaseException:
            await self._session.rollback()
            raise

    async def rollback(self) -> None:
        await self._session.rollback()

    async def execute_transactional[T](self, action: Callable[[], Awaitable[T]]) -> T:
        """Runs `action` in a transaction and commits, or rolls back when it raises.

        Inside an already active transaction the action simply runs and the outer owner
        decides the outcome. Otherwise transient failures repeat the whole transaction.
        """
        if self._session.in_transaction():
            return await action()

        async def run() -> T:
            await self._session.begin()
            try:
                result = await action()
                await self.commit()
            except BaseException:
                logger.debug("Transaction rolled back.")
                await self._session.rollback()
                raise
            return result

        return await retry_on_transient(
            run,
            attempts=self._retry_attempts,
            max_delay_seconds=self._retry_max_delay_seconds,
        )
