"""Declarative RabbitMQ topology: which exchanges to publish to and which queues to consume."""

from dataclasses import dataclass
from logging import getLogger
from threading import RLock

from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from platform_messaging.addressing import primary_exchange_name, routing_key_of

logger = getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PublishTopology:
    exchange_name: str


@dataclass(frozen=True, slots=True)
class ListenerTopology:
    queue_name: str
    exchange_name: str
    routing_key: str


def durable_direct_exchange(name: str) -> RabbitExchange:
    """The exchange kind used everywhere: direct and durable."""
    return RabbitExchange(name, type=ExchangeType.DIRECT, durable=True)


def durable_queue(name: str) -> RabbitQueue:
    return RabbitQueue(name, durable=True)


def dead_letter_exchange_name(queue_name: str) -> str:
    """The direct exchange that receives messages rejected by `queue_name`."""
    return f"{queue_name}.dead_letter_exchange"


def dead_letter_queue_name(queue_name: str) -> str:
    return f"{queue_name}.dead_letter"


def listener_queue(listener: ListenerTopology) -> RabbitQueue:
    """The consumer queue; rejected messages are routed to its dead-letter queue.

    Declared the same way at startup and by the subscriber, so the arguments must match.
    """
    return RabbitQueue(
        listener.queue_name,
        durable=True,
        routing_key=listener.routing_key,
        arguments={"x-dead-letter-exchange": dead_letter_exchange_name(listener.queue_name)},
    )


class MessageTopology:
    """Collects the exchanges and queues a service uses so they can be provisioned at startup.

    Safe to share between threads. Registering the same entry twice has no effect.
    """

    def __init__(self) -> None:
        self._lock = RLock()
        self._publishers: dict[PublishTopology, None] = {}
        self._listeners: dict[ListenerTopology, None] = {}

    def publish_to_primary_exchange(self, message_type: type) -> PublishTopology:
        """Registers the durable direct exchange `<message_name>.primary_exchange`."""
        topology = PublishTopology(primary_exchange_name(routing_key_of(message_type)))
        with self._lock:
            self._publishers[topology] = None
        return topology

    def listen_to_primary_exchange(
        self, message_type: type, queue_name: str | None = None
    ) -> ListenerTopology:
        """Registers a durable queue bound to the primary exchange of `message_type`.

        The binding key is the snake_case message name; the queue defaults to the same name.
        """
        message_name = routing_key_of(message_type)
        topology = ListenerTopology(
            queue_name=queue_name or message_name,
            exchange_name=primary_exchange_name(message_name),
            routing_key=message_name,
        )
        with self._lock:
            self._listeners[topology] = None
        return topology

    @property
    def publishers(self) -> tuple[PublishTopology, ...]:
        with self._lock:
            return tuple(self._publishers)

    @property
    def listeners(self) -> tuple[ListenerTopology, ...]:
        with self._lock:
            return tuple(self._listeners)


async def provision_topology(broker: RabbitBroker, topology: MessageTopology) -> None:
    """Declares every registered exchange, queue and binding on the server.

    Listener queues are declared with the same arguments the subscriber uses (see
    `listener_queue`), so RabbitMQ never sees conflicting declarations.

    Raises:
        Exception: Whatever the broker raises when the server cannot be reached or refuses a
            declaration; it is logged and re-raised so startup fails visibly.
    """
    publishers = topology.publishers
    listeners = topology.listeners
    if not publishers and not listeners:
        logger.warning("No RabbitMQ topology was registered before provisioning.")
        return
    logger.info(
        "Provisioning RabbitMQ topology: %d publish exchange(s), %d queue(s)",
        len(publishers),
        len(listeners),
    )
    try:
        await broker.connect()
        for publisher in publishers:
            await broker.declare_exchange(durable_direct_exchange(publisher.exchange_name))
        for listener in listeners:
            dead_letter_exchange = await broker.declare_exchange(
                durable_direct_exchange(dead_letter_exchange_name(listener.queue_name))
            )
            dead_letter_queue = await broker.declare_queue(
                durable_queue(dead_letter_queue_name(listener.queue_name))
            )
            await dead_letter_queue.bind(dead_letter_exchange, routing_key=listener.routing_key)
            exchange = await broker.declare_exchange(
                durable_direct_exchange(listener.exchange_name)
            )
            queue = await broker.declare_queue(listener_queue(listener))
            await queue.bind(exchange, routing_key=listener.routing_key)
    except Exception:
        logger.exception("RabbitMQ topology provisioning failed.")
        raise
