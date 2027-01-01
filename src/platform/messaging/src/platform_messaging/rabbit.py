"""RabbitMQ broker factory, direct publisher and health probe."""

from logging import getLogger
from typing import Any

from faststream.rabbit import RabbitBroker
from faststream.rabbit.opentelemetry import RabbitTelemetryMiddleware

from platform_abstractions.messages import MessageEnvelope
from platform_messaging.addressing import resolve_destination
from platform_messaging.options import RabbitMqOptions
from platform_messaging.topology import durable_direct_exchange
from platform_messaging.wire import WireCodec, WireMessage

logger = getLogger(__name__)


def create_rabbit_broker(options: RabbitMqOptions) -> RabbitBroker:
    """Builds the broker; it connects when the host starts or on first publish.

    The telemetry middleware records a span per published and consumed message and propagates
    the trace context in the message headers.
    """
    middlewares = (RabbitTelemetryMiddleware(),) if options.enable_tracing else ()
    return RabbitBroker(
        options.amqp_url(),
        timeout=options.startup_timeout_seconds,
        middlewares=middlewares,
    )


class FastStreamDirectPublisher:
    """Publishes envelopes straight to RabbitMQ, bypassing the outbox.

    The envelope metadata travels in the message headers and in the native AMQP properties
    (`message_id`, `correlation_id`, `type`, `timestamp`); the body is the serialized message.
    Messages are persistent. The exchange is declared (durable, direct) on first use.
    """

    def __init__(
        self,
        broker: RabbitBroker,
        codec: WireCodec,
        options: RabbitMqOptions,
    ) -> None:
        self._broker = broker
        self._codec = codec
        self._options = options

    async def publish(self, envelope: MessageEnvelope[Any]) -> None:
        await self.publish_wire(self._codec.encode(envelope), envelope)

    async def publish_wire(
        self, wire: WireMessage, envelope: MessageEnvelope[Any] | None = None
    ) -> None:
        """Publishes an already encoded message; the outbox relay uses this to avoid decoding."""
        metadata = envelope.metadata if envelope is not None else self._codec.decode_metadata(wire)
        destination = resolve_destination(
            metadata,
            configure_consume_topology=self._options.configure_consume_topology,
        )
        await self._broker.publish(
            wire.body,
            exchange=durable_direct_exchange(destination.exchange),
            routing_key=destination.routing_key,
            headers=dict(wire.headers),
            correlation_id=wire.correlation_id,
            message_id=wire.message_id,
            message_type=wire.message_type,
            content_type=wire.content_type,
            timestamp=wire.created,
            persist=True,
            mandatory=False,
        )
        logger.debug(
            "Published %s to exchange %s with routing key %r",
            metadata.name,
            destination.exchange,
            destination.routing_key,
        )


class RabbitPinger:
    """Adapts the broker to `platform_health_check.PingCheck`.

    Example:
        `PingCheck(RabbitPinger(broker), name="rabbitmq", tags=("ready",))`
    """

    def __init__(self, broker: RabbitBroker, *, timeout_seconds: float = 5.0) -> None:
        self._broker = broker
        self._timeout_seconds = timeout_seconds

    async def ping(self) -> bool:
        """True when the broker is connected, False when it does not answer in time."""
        return await self._broker.ping(self._timeout_seconds)
