"""External event bus: integration events go to the outbox, or straight to the broker."""

from logging import getLogger
from typing import Any
from uuid import UUID

from platform_abstractions.messages import (
    BusDirectPublisher,
    MessageEnvelope,
    MessageMetadataAccessor,
    MessagePersistenceService,
)
from platform_core.messages import MessageEnvelopeFactory

logger = getLogger(__name__)


class MessagingExternalEventBus:
    """Publishes integration events to other services.

    With a persistence service (the outbox) the event is stored in the caller's database
    transaction and relayed after commit, so it is published if, and only if, the business
    change commits. Without one the event is sent to the broker immediately.

    Correlation and causation ids default to those of the message being handled, so a chain
    of services keeps one correlation id.
    """

    def __init__(
        self,
        *,
        envelope_factory: MessageEnvelopeFactory,
        direct_publisher: BusDirectPublisher,
        metadata_accessor: MessageMetadataAccessor,
        persistence: MessagePersistenceService | None = None,
    ) -> None:
        self._envelope_factory = envelope_factory
        self._direct_publisher = direct_publisher
        self._metadata_accessor = metadata_accessor
        self._persistence = persistence

    async def publish(
        self,
        message: object,
        *,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        envelope = self._envelope_factory.create(
            message,
            correlation_id=correlation_id or self._metadata_accessor.get_correlation_id(),
            causation_id=causation_id or self._metadata_accessor.get_causation_id(),
        )
        await self.publish_envelope(envelope)

    async def publish_envelope(self, envelope: MessageEnvelope[Any]) -> None:
        if self._persistence is not None:
            await self._persistence.add_publish_message(envelope)
            return
        await self._direct_publisher.publish(envelope)


class NullExternalEventBus:
    """Drops integration events; for services that run without a message broker."""

    async def publish(
        self,
        message: object,
        *,
        correlation_id: UUID | None = None,  # noqa: ARG002 - protocol signature
        causation_id: UUID | None = None,  # noqa: ARG002 - protocol signature
    ) -> None:
        logger.debug("Dropping %s: messaging is disabled.", type(message).__name__)

    async def publish_envelope(self, envelope: MessageEnvelope[Any]) -> None:
        logger.debug("Dropping %s: messaging is disabled.", envelope.metadata.name)
