from dataclasses import dataclass
from unittest.mock import AsyncMock
from uuid import uuid4

from platform_core.messages import ContextVarMessageMetadataAccessor, MessageEnvelopeFactory
from platform_messaging.event_bus import MessagingExternalEventBus, NullExternalEventBus


@dataclass(frozen=True)
class BusShipmentSent:
    shipment_id: int


def _bus(
    factory: MessageEnvelopeFactory, *, persistence: AsyncMock | None
) -> tuple[MessagingExternalEventBus, AsyncMock]:
    direct = AsyncMock()
    bus = MessagingExternalEventBus(
        envelope_factory=factory,
        direct_publisher=direct,
        metadata_accessor=ContextVarMessageMetadataAccessor(),
        persistence=persistence,
    )
    return bus, direct


async def should_store_in_the_outbox_when_a_persistence_service_is_configured(
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    persistence = AsyncMock()
    bus, direct = _bus(envelope_factory, persistence=persistence)

    await bus.publish(BusShipmentSent(shipment_id=1))

    persistence.add_publish_message.assert_awaited_once()
    direct.publish.assert_not_awaited()


async def should_publish_directly_when_no_persistence_service_is_configured(
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    bus, direct = _bus(envelope_factory, persistence=None)

    await bus.publish(BusShipmentSent(shipment_id=1))

    direct.publish.assert_awaited_once()


async def should_carry_the_given_ids_when_publishing(
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    persistence = AsyncMock()
    bus, _ = _bus(envelope_factory, persistence=persistence)
    correlation, causation = uuid4(), uuid4()

    await bus.publish(
        BusShipmentSent(shipment_id=1), correlation_id=correlation, causation_id=causation
    )

    (envelope,) = persistence.add_publish_message.await_args.args
    assert envelope.metadata.correlation_id == correlation
    assert envelope.metadata.causation_id == causation


async def should_inherit_the_ambient_correlation_id_when_none_is_given(
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    persistence = AsyncMock()
    accessor = ContextVarMessageMetadataAccessor()
    bus = MessagingExternalEventBus(
        envelope_factory=envelope_factory,
        direct_publisher=AsyncMock(),
        metadata_accessor=accessor,
        persistence=persistence,
    )
    ambient = envelope_factory.create(BusShipmentSent(shipment_id=0), correlation_id=uuid4())

    with accessor.use(ambient.metadata):
        await bus.publish(BusShipmentSent(shipment_id=2))

    (envelope,) = persistence.add_publish_message.await_args.args
    assert envelope.metadata.correlation_id == ambient.metadata.correlation_id


async def should_drop_everything_when_using_the_null_bus(
    envelope_factory: MessageEnvelopeFactory,
) -> None:
    bus = NullExternalEventBus()

    await bus.publish(BusShipmentSent(shipment_id=1))
    await bus.publish_envelope(envelope_factory.create(BusShipmentSent(shipment_id=1)))
