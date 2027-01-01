from uuid import uuid4

import pytest

from platform_abstractions.messages import MessageHeaders, MessageMetadata
from platform_messaging.addressing import (
    primary_exchange_name,
    resolve_destination,
    routing_key_of,
)


class OrderPlaced:
    pass


def _metadata(name: str = "order_placed", **headers: str) -> MessageMetadata:
    return MessageMetadata(message_id=uuid4(), name=name, type="t", headers=headers)


def should_snake_case_the_class_name_when_building_a_routing_key() -> None:
    assert routing_key_of(OrderPlaced) == "order_placed"


@pytest.mark.parametrize("name", ["OrderPlaced", "order_placed"])
def should_append_the_postfix_when_naming_the_primary_exchange(name: str) -> None:
    assert primary_exchange_name(name) == "order_placed.primary_exchange"


def should_route_by_message_name_when_consume_topology_is_off() -> None:
    destination = resolve_destination(_metadata())

    assert destination.exchange == "order_placed.primary_exchange"
    assert destination.routing_key == "order_placed"


def should_use_an_empty_routing_key_when_consume_topology_is_on_and_no_queue_is_set() -> None:
    destination = resolve_destination(_metadata(), configure_consume_topology=True)

    assert destination.routing_key == ""


def should_route_to_the_queue_header_when_one_is_present() -> None:
    destination = resolve_destination(
        _metadata(**{MessageHeaders.QUEUE: "billing"}), configure_consume_topology=True
    )

    assert destination.routing_key == "billing"


def should_honor_the_exchange_header_when_one_is_present() -> None:
    destination = resolve_destination(_metadata(**{MessageHeaders.EXCHANGE_OR_TOPIC: "custom"}))

    assert destination.exchange == "custom"
