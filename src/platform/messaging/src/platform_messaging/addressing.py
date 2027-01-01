"""Where a message is published: exchange and routing key derived from its metadata."""

from dataclasses import dataclass

from platform_abstractions.messages import MessageHeaders, MessageMetadata
from platform_core.naming import to_snake_case, underscore
from platform_messaging.constants import PRIMARY_EXCHANGE_POSTFIX


def routing_key_of(message_type: type) -> str:
    """The snake_case name of a message class, used as routing key and queue name."""
    return underscore(message_type)


def primary_exchange_name(message_name: str) -> str:
    """The exchange all subscribers of a message bind their queue to."""
    return f"{to_snake_case(message_name)}{PRIMARY_EXCHANGE_POSTFIX}"


@dataclass(frozen=True, slots=True)
class Destination:
    exchange: str
    routing_key: str


def resolve_destination(
    metadata: MessageMetadata, *, configure_consume_topology: bool = False
) -> Destination:
    """Chooses the exchange and routing key for a message.

    The exchange comes from the `exchange-or-topic` header, else the primary exchange of the
    message name. The routing key is the `queue` header, else the message name. With
    `configure_consume_topology` and no queue header the routing key is empty, which suits
    fanout-style exchanges.
    """
    headers = metadata.headers
    exchange = headers.get(MessageHeaders.EXCHANGE_OR_TOPIC) or primary_exchange_name(metadata.name)
    queue = headers.get(MessageHeaders.QUEUE)
    if queue or not configure_consume_topology:
        return Destination(exchange=exchange, routing_key=queue or metadata.name)
    return Destination(exchange=exchange, routing_key="")
