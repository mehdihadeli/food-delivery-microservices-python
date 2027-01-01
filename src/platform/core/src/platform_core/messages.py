"""Message metadata propagation and envelope creation."""

from collections.abc import Generator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from platform_abstractions.messages import MessageEnvelope, MessageMetadata
from platform_core.events import new_event_id, utc_now
from platform_core.naming import underscore
from platform_core.type_mapper import TypeMapper, default_type_mapper

_current_metadata: ContextVar[MessageMetadata | None] = ContextVar(
    "platform_current_message_metadata", default=None
)
_current_correlation_id: ContextVar[UUID | None] = ContextVar(
    "platform_current_correlation_id", default=None
)


@contextmanager
def use_correlation_id(correlation_id: UUID) -> Generator[None]:
    """Binds a correlation id (for example from an inbound HTTP header) to the current context."""
    token = _current_correlation_id.set(correlation_id)
    try:
        yield
    finally:
        _current_correlation_id.reset(token)


def current_correlation_id() -> UUID | None:
    """The correlation id of the message being handled, else the one bound to the context."""
    metadata = _current_metadata.get()
    if metadata is not None and metadata.correlation_id is not None:
        return metadata.correlation_id
    return _current_correlation_id.get()


class ContextVarMessageMetadataAccessor:
    """Tracks the message being handled in a `ContextVar`, so it flows across `await`s."""

    def get_correlation_id(self) -> UUID | None:
        return current_correlation_id()

    def get_causation_id(self) -> UUID | None:
        """The id of the message being handled: the cause of anything published now."""
        metadata = _current_metadata.get()
        return metadata.message_id if metadata is not None else None

    @contextmanager
    def use(self, metadata: MessageMetadata) -> Generator[None]:
        token = _current_metadata.set(metadata)
        try:
            yield
        finally:
            _current_metadata.reset(token)


class MessageEnvelopeFactory:
    """Wraps messages in envelopes carrying their name, type, ids and headers."""

    def __init__(self, type_mapper: TypeMapper | None = None) -> None:
        self._type_mapper = type_mapper or default_type_mapper

    def create[TMessage](
        self,
        message: TMessage,
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> MessageEnvelope[TMessage]:
        """Builds an envelope, reusing the message's own `message_id`/`created` when present."""
        message_type = type(message)
        message_id = getattr(message, "message_id", None) or new_event_id()
        created = getattr(message, "created", None) or utc_now()
        metadata = MessageMetadata(
            message_id=message_id,
            name=underscore(message_type),
            type=self._type_mapper.name_of(message_type),
            created=created,
            correlation_id=correlation_id,
            causation_id=causation_id,
            headers=dict(headers or {}),
        )
        return MessageEnvelope(message=message, metadata=metadata)
