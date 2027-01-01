from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from faststream.rabbit import RabbitBroker

from platform_messaging.topology import MessageTopology, provision_topology


class TopologyOrderPlaced:
    pass


def _fake_broker() -> tuple[RabbitBroker, AsyncMock, MagicMock]:
    queue = MagicMock()
    queue.bind = AsyncMock()
    broker = AsyncMock()
    broker.declare_exchange.return_value = "exchange-object"
    broker.declare_queue.return_value = queue
    return cast("RabbitBroker", broker), broker, queue


def should_register_each_entry_once_when_registering_twice() -> None:
    topology = MessageTopology()

    topology.publish_to_primary_exchange(TopologyOrderPlaced)
    topology.publish_to_primary_exchange(TopologyOrderPlaced)
    topology.listen_to_primary_exchange(TopologyOrderPlaced)
    topology.listen_to_primary_exchange(TopologyOrderPlaced)

    assert len(topology.publishers) == 1
    assert len(topology.listeners) == 1


def should_name_the_queue_after_the_message_when_no_queue_is_given() -> None:
    listener = MessageTopology().listen_to_primary_exchange(TopologyOrderPlaced)

    assert listener.queue_name == "topology_order_placed"
    assert listener.exchange_name == "topology_order_placed.primary_exchange"
    assert listener.routing_key == "topology_order_placed"


def should_use_the_given_queue_name_when_one_is_provided() -> None:
    listener = MessageTopology().listen_to_primary_exchange(TopologyOrderPlaced, "billing")

    assert listener.queue_name == "billing"


async def should_declare_and_bind_everything_when_provisioning() -> None:
    topology = MessageTopology()
    topology.publish_to_primary_exchange(TopologyOrderPlaced)
    topology.listen_to_primary_exchange(TopologyOrderPlaced, "billing")
    broker, mock, queue = _fake_broker()

    await provision_topology(broker, topology)

    mock.connect.assert_awaited_once()
    # publish exchange, dead-letter exchange, listener exchange
    assert mock.declare_exchange.await_count == 3
    # dead-letter queue, listener queue
    assert mock.declare_queue.await_count == 2
    listener_queue_arguments = mock.declare_queue.await_args_list[1].args[0].arguments
    assert listener_queue_arguments is not None
    assert listener_queue_arguments["x-dead-letter-exchange"] == "billing.dead_letter_exchange"
    assert queue.bind.await_count == 2
    queue.bind.assert_any_await("exchange-object", routing_key="topology_order_placed")


async def should_bind_dead_letter_queue_when_provisioning_listener() -> None:
    topology = MessageTopology()
    topology.listen_to_primary_exchange(TopologyOrderPlaced, "billing")
    broker, mock, _ = _fake_broker()

    await provision_topology(broker, topology)

    declared_names = [call.args[0].name for call in mock.declare_queue.await_args_list]
    assert declared_names == ["billing.dead_letter", "billing"]
    declared_exchanges = [call.args[0].name for call in mock.declare_exchange.await_args_list]
    assert "billing.dead_letter_exchange" in declared_exchanges


async def should_not_connect_when_the_topology_is_empty() -> None:
    broker, mock, _ = _fake_broker()

    await provision_topology(broker, MessageTopology())

    mock.connect.assert_not_awaited()


async def should_reraise_when_the_server_refuses_a_declaration() -> None:
    topology = MessageTopology()
    topology.publish_to_primary_exchange(TopologyOrderPlaced)
    broker, mock, _ = _fake_broker()
    mock.declare_exchange.side_effect = RuntimeError("refused")

    with pytest.raises(RuntimeError, match="refused"):
        await provision_topology(broker, topology)
