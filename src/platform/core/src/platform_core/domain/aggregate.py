"""Aggregate roots: state-based (`Aggregate`) and event-sourced (`EventSourcedAggregate`)."""

from collections.abc import Callable, Iterable, Sequence
from typing import Any, ClassVar

from platform_abstractions.domain import BusinessRule
from platform_abstractions.events import DomainEvent
from platform_core.domain.entity import AuditableEntity, Entity
from platform_core.domain.rules import check_rule
from platform_core.exceptions import DomainException

_APPLIES_TO = "_applies_to_event"
_QUEUE_ATTRIBUTE = "_uncommitted_domain_events"


class Aggregate[TId](Entity[TId]):
    """Entity that is the consistency boundary and collects the domain events it raises.

    The event queue is created lazily so ORM-loaded instances (which skip `__init__`) work.
    """

    original_version: int = -1

    @property
    def _event_queue(self) -> list[DomainEvent]:
        return self.__dict__.setdefault(_QUEUE_ATTRIBUTE, [])

    def add_domain_event(self, domain_event: DomainEvent) -> None:
        """Queues the event, stamped with the aggregate id and its sequence number.

        An event whose `event_id` is already queued is ignored.
        """
        queue = self._event_queue
        if any(queued.event_id == domain_event.event_id for queued in queue):
            return
        sequence = max(self.original_version, -1) + len(queue) + 1
        queue.append(domain_event.with_aggregate(self.id, sequence))

    def has_uncommitted_domain_events(self) -> bool:
        return bool(self._event_queue)

    def get_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        return tuple(self._event_queue)

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        """Returns and clears the queued events."""
        events = tuple(self._event_queue)
        self._event_queue.clear()
        return events

    def clear_domain_events(self) -> None:
        self._event_queue.clear()

    def check_rule(self, rule: BusinessRule) -> None:
        """Raises when `rule` is broken. See `platform_core.domain.rules.check_rule`."""
        check_rule(rule)


class AuditAggregate[TId](Aggregate[TId], AuditableEntity[TId]):
    """Aggregate that also records its last modification."""


def applies[F: Callable[..., None]](event_type: type) -> Callable[[F], F]:
    """Marks a method of an `EventSourcedAggregate` as the state transition for `event_type`."""

    def decorator(method: F) -> F:
        setattr(method, _APPLIES_TO, event_type)
        return method

    return decorator


class EventSourcedAggregate[TId](Aggregate[TId]):
    """Aggregate whose state is the fold of its events.

    Declare transitions with `@applies(EventType)`. Both versions start at -1, meaning
    "no events yet", so the first event brings them to 0.
    """

    current_version: int = -1
    _appliers: ClassVar[dict[type, str]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:  # noqa: ANN401 - forwards to super
        super().__init_subclass__(**kwargs)
        appliers = dict(cls._appliers)
        for name, member in vars(cls).items():
            event_type = getattr(member, _APPLIES_TO, None)
            if event_type is not None:
                appliers[event_type] = name
        cls._appliers = appliers

    def when(self, event: object) -> None:
        """Dispatches `event` to the method registered for its type or nearest base type."""
        for candidate in type(event).__mro__:
            name = self._appliers.get(candidate)
            if name is not None:
                getattr(self, name)(event)
                return
        message = f"{type(self).__name__} has no transition for {type(event).__name__}."
        raise DomainException(message, status_code=500)

    def apply_event(self, event: DomainEvent, *, is_new: bool = True) -> None:
        """Applies a new event to the state and queues it for persistence."""
        if any(queued.event_id == event.event_id for queued in self._event_queue):
            return
        self.when(event)
        self.current_version += 1
        if is_new:
            self._event_queue.append(event.with_aggregate(self.id, self.current_version))

    def fold(self, event: object) -> None:
        """Applies a persisted event while rebuilding state; never queues it."""
        self.when(event)
        self.current_version += 1
        self.original_version += 1

    def load_from_history(self, history: Iterable[DomainEvent]) -> None:
        for event in history:
            self.fold(event)

    def dequeue_uncommitted_domain_events(self) -> Sequence[DomainEvent]:
        """Returns and clears the queue; the persisted version catches up with the current one."""
        events = super().dequeue_uncommitted_domain_events()
        self.original_version = self.current_version
        return events


def create_aggregate[TAggregate](aggregate_type: type[TAggregate]) -> TAggregate:
    """Creates an empty aggregate without calling `__init__`, ready for `load_from_history`."""
    return aggregate_type.__new__(aggregate_type)
