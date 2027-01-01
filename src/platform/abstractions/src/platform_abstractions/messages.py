"""Messaging contracts: messages, envelopes, metadata and publishing ports."""

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol, runtime_checkable
from uuid import UUID, uuid4


class MessageHeaders:
    """Transport header names carried with every message."""

    MESSAGE_ID = "message-id"
    MESSAGE_TYPE = "message-type"
    MESSAGE_NAME = "message-name"
    CORRELATION_ID = "correlation-id"
    CAUSATION_ID = "causation-id"
    CREATED = "created"
    EXCHANGE_OR_TOPIC = "exchange-or-topic"
    QUEUE = "queue"


@runtime_checkable
class Message(Protocol):
    @property
    def message_id(self) -> UUID: ...

    @property
    def created(self) -> datetime: ...


@runtime_checkable
class IntegrationEvent(Message, Protocol):
    """A message published to other services after the local transaction commits."""


@dataclass(frozen=True, slots=True)
class MessageMetadata:
    message_id: UUID
    name: str
    type: str
    created: datetime = field(default_factory=lambda: datetime.now(UTC))
    correlation_id: UUID | None = None
    causation_id: UUID | None = None
    headers: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class MessageEnvelope[TMessage]:
    message: TMessage
    metadata: MessageMetadata


@dataclass(frozen=True, slots=True)
class StreamEventMetadata:
    event_id: str
    stream_position: int
    log_position: int | None = None
    correlation_id: UUID | None = None
    causation_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class StreamEventEnvelope[TEvent]:
    data: TEvent
    metadata: StreamEventMetadata


class MessageHandler[TMessage](ABC):
    @abstractmethod
    async def handle(self, message: TMessage) -> None: ...


class MessageEnvelopeHandler[TMessage](ABC):
    @abstractmethod
    async def handle(self, envelope: MessageEnvelope[TMessage]) -> None: ...


class MessagePublisher(Protocol):
    """Publishes an envelope to in-process subscribers."""

    async def publish(self, envelope: MessageEnvelope[object]) -> None: ...


class BusDirectPublisher(Protocol):
    """Publishes straight to the broker, bypassing the outbox."""

    async def publish(self, envelope: MessageEnvelope[object]) -> None: ...


class ExternalEventBus(Protocol):
    """Publishes integration events to other services (through the outbox when enabled)."""

    async def publish(
        self,
        message: object,
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None: ...

    async def publish_envelope(self, envelope: MessageEnvelope[object]) -> None: ...


class MessagePersistenceService(Protocol):
    """Stores messages for later delivery (outbox) or de-duplication (inbox)."""

    async def add_publish_message(self, envelope: MessageEnvelope[object]) -> None: ...

    async def add_received_message(self, envelope: MessageEnvelope[object]) -> None: ...

    async def add_internal_message(self, command: object) -> None: ...

    async def add_notification(self, notification: object) -> None: ...


class MessageMetadataAccessor(Protocol):
    """Ambient access to the metadata of the message currently being handled."""

    def get_correlation_id(self) -> UUID | None: ...

    def get_causation_id(self) -> UUID | None: ...

    def use(self, metadata: MessageMetadata) -> AbstractContextManager[None]: ...


def new_message_id() -> UUID:
    return uuid4()


def iter_headers(metadata: MessageMetadata) -> Iterator[tuple[str, str]]:
    """Yields the transport headers describing `metadata`, custom headers last."""
    yield MessageHeaders.MESSAGE_ID, str(metadata.message_id)
    yield MessageHeaders.MESSAGE_TYPE, metadata.type
    yield MessageHeaders.MESSAGE_NAME, metadata.name
    yield MessageHeaders.CREATED, metadata.created.isoformat()
    if metadata.correlation_id is not None:
        yield MessageHeaders.CORRELATION_ID, str(metadata.correlation_id)
    if metadata.causation_id is not None:
        yield MessageHeaders.CAUSATION_ID, str(metadata.causation_id)
    yield from metadata.headers.items()
