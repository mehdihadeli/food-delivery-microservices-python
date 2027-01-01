"""Session hooks that stamp audit data, soft-delete rows and collect domain events.

They are the SQLAlchemy counterpart of the EF Core `SaveChangesInterceptor`s:

1. id generation for new entities without an id,
2. soft delete (a delete becomes `is_deleted = True`),
3. optimistic-concurrency version bump for aggregates that raised events,
4. audit stamping,
5. moving aggregate domain events into the request's `AggregatesDomainEventsRequestStorage`.

Reads additionally get a global filter hiding soft-deleted rows.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from logging import getLogger
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, UOWTransaction, with_loader_criteria

from platform_core.domain.entity import Entity
from platform_persistence_postgres.base import (
    AuditMixin,
    CreationAuditMixin,
    SoftDeleteMixin,
    utc_now,
)

if TYPE_CHECKING:
    from platform_abstractions.events import AggregatesDomainEventsRequestStorage

logger = getLogger(__name__)

DOMAIN_EVENTS_STORAGE_KEY = "platform.domain_events_storage"
"""`Session.info` key holding the request's `AggregatesDomainEventsRequestStorage`."""

INCLUDE_DELETED_OPTION = "include_deleted"
"""Execution option that disables the soft-delete filter for one statement."""


@dataclass(frozen=True, slots=True, kw_only=True)
class InterceptorOptions:
    """Behaviour of the session interceptors.

    Attributes:
        current_user: Returns the identity stored in `created_by` / `last_modified_by`.
        clock: Returns the timestamp stored in the audit columns.
        id_generator: Creates ids for new entities whose `id` is None (for example
            `SnowflakeIdGenerator.new_id`). Entities keep ids that are already set.
    """

    current_user: Callable[[], str | None] = lambda: None
    clock: Callable[[], datetime] = utc_now
    id_generator: Callable[[], object] | None = None


def _generate_ids(session: Session, options: InterceptorOptions) -> None:
    if options.id_generator is None:
        return
    for instance in session.new:
        if isinstance(instance, Entity) and getattr(instance, "id", None) is None:
            instance.id = options.id_generator()


def _apply_soft_delete(session: Session) -> None:
    for instance in session.new:
        if isinstance(instance, SoftDeleteMixin) and instance.is_deleted is None:
            instance.is_deleted = False
    for instance in list(session.deleted):
        if isinstance(instance, SoftDeleteMixin):
            instance.is_deleted = True
            # Adding a deleted instance back turns the DELETE into an UPDATE.
            session.add(instance)


def _has_events(instance: object) -> bool:
    has_events = getattr(instance, "has_uncommitted_domain_events", None)
    return bool(has_events()) if callable(has_events) else False


def _tracked_aggregates(session: Session) -> list[object]:
    candidates = [*session.identity_map.values(), *session.new]
    return [instance for instance in candidates if _has_events(instance)]


def _bump_versions(session: Session) -> None:
    for instance in _tracked_aggregates(session):
        if not hasattr(instance, "original_version"):
            continue
        versioned = cast("Any", instance)
        current: int = versioned.original_version if versioned.original_version is not None else -1
        versioned.original_version = max(current, -1) + 1


def _stamp_audit(session: Session, options: InterceptorOptions) -> None:
    now = options.clock()
    user = options.current_user()
    for instance in session.new:
        if isinstance(instance, CreationAuditMixin):
            if instance.created is None:
                instance.created = now
            if instance.created_by is None:
                instance.created_by = user
    for instance in session.dirty:
        if isinstance(instance, AuditMixin) and session.is_modified(instance):
            instance.last_modified = now
            instance.last_modified_by = user


def _store_domain_events(session: Session) -> None:
    storage: AggregatesDomainEventsRequestStorage | None = session.info.get(
        DOMAIN_EVENTS_STORAGE_KEY
    )
    if storage is None:
        return
    for instance in (*session.new, *session.dirty, *session.deleted):
        storage.add_events_from_aggregate(instance)


def install_interceptors(session_class: type[Session], options: InterceptorOptions) -> None:
    """Registers the hooks on `session_class` (a dedicated `Session` subclass).

    Listeners attach to a class, so pass a subclass created for one session factory rather
    than `Session` itself.
    """

    @event.listens_for(session_class, "before_flush")
    def before_flush(
        session: Session,
        _flush_context: UOWTransaction,
        _instances: object,
    ) -> None:
        _generate_ids(session, options)
        _apply_soft_delete(session)
        _bump_versions(session)
        _stamp_audit(session, options)
        _store_domain_events(session)

    @event.listens_for(session_class, "do_orm_execute")
    def hide_soft_deleted(state: ORMExecuteState) -> None:
        if (
            state.is_select
            and not state.is_column_load
            and not state.is_relationship_load
            and not state.execution_options.get(INCLUDE_DELETED_OPTION, False)
        ):
            state.statement = state.statement.options(
                with_loader_criteria(
                    SoftDeleteMixin,
                    lambda cls: cls.is_deleted.is_(False),
                    include_aliases=True,
                )
            )
