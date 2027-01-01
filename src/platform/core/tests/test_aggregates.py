from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from platform_core.domain.aggregate import (
    Aggregate,
    EventSourcedAggregate,
    applies,
    create_aggregate,
)
from platform_core.events import DomainEventBase
from platform_core.exceptions import DomainException


@dataclass(frozen=True, kw_only=True)
class OrderPlaced(DomainEventBase):
    order_id: UUID


@dataclass(frozen=True, kw_only=True)
class ItemAdded(DomainEventBase):
    sku: str


@dataclass(frozen=True, kw_only=True)
class Unknown(DomainEventBase):
    pass


class Order(EventSourcedAggregate[UUID]):
    def __init__(self) -> None:
        self.skus: list[str] = []

    @classmethod
    def place(cls, order_id: UUID) -> "Order":
        order = cls()
        order.apply_event(OrderPlaced(order_id=order_id))
        return order

    def add_item(self, sku: str) -> None:
        self.apply_event(ItemAdded(sku=sku))

    @applies(OrderPlaced)
    def _on_placed(self, event: OrderPlaced) -> None:
        self.id = event.order_id

    @applies(ItemAdded)
    def _on_item_added(self, event: ItemAdded) -> None:
        self.skus.append(event.sku)


class Basket(Aggregate[int]):
    def __init__(self, basket_id: int) -> None:
        self.id = basket_id


def should_stamp_events_with_aggregate_when_adding_to_state_based_aggregate() -> None:
    basket = Basket(7)

    basket.add_domain_event(DomainEventBase())
    basket.add_domain_event(DomainEventBase())

    events = basket.get_uncommitted_domain_events()
    assert [event.aggregate_id for event in events] == [7, 7]
    assert [event.aggregate_sequence_number for event in events] == [0, 1]


def should_ignore_event_when_same_event_id_is_added_twice() -> None:
    basket = Basket(1)
    event = DomainEventBase()

    basket.add_domain_event(event)
    basket.add_domain_event(event)

    assert len(basket.get_uncommitted_domain_events()) == 1


def should_clear_queue_when_dequeuing_events() -> None:
    basket = Basket(1)
    basket.add_domain_event(DomainEventBase())

    dequeued = basket.dequeue_uncommitted_domain_events()

    assert len(dequeued) == 1
    assert basket.has_uncommitted_domain_events() is False


def should_work_without_init_when_instance_is_created_by_orm_style_loading() -> None:
    basket = Basket.__new__(Basket)

    assert basket.has_uncommitted_domain_events() is False


def should_apply_and_queue_events_when_new_events_are_raised() -> None:
    order_id = uuid4()

    order = Order.place(order_id)
    order.add_item("pizza")

    assert order.id == order_id
    assert order.skus == ["pizza"]
    assert order.current_version == 1
    assert order.original_version == -1
    events = order.get_uncommitted_domain_events()
    assert [event.aggregate_sequence_number for event in events] == [0, 1]
    assert all(event.aggregate_id == order_id for event in events)


def should_advance_original_version_when_events_are_dequeued() -> None:
    order = Order.place(uuid4())
    order.add_item("pizza")

    order.dequeue_uncommitted_domain_events()

    assert order.original_version == order.current_version == 1


def should_rebuild_state_without_queueing_when_loading_history() -> None:
    order_id = uuid4()
    history = [OrderPlaced(order_id=order_id), ItemAdded(sku="a"), ItemAdded(sku="b")]
    order = create_aggregate(Order)
    order.skus = []

    order.load_from_history(history)

    assert order.id == order_id
    assert order.skus == ["a", "b"]
    assert order.original_version == order.current_version == 2
    assert order.has_uncommitted_domain_events() is False


def should_raise_when_no_transition_exists_for_event() -> None:
    order = Order.place(uuid4())

    with pytest.raises(DomainException, match="no transition"):
        order.apply_event(Unknown())


def should_not_apply_event_twice_when_same_event_is_applied_again() -> None:
    order = Order.place(uuid4())
    event = ItemAdded(sku="a")

    order.apply_event(event)
    order.apply_event(event)

    assert order.skus == ["a"]


def should_inherit_transitions_when_subclassing_an_aggregate() -> None:
    class SpecialOrder(Order):
        @applies(Unknown)
        def _on_unknown(self, event: Unknown) -> None:
            self.skus.append("unknown")

    order = SpecialOrder.place(uuid4())
    order.apply_event(Unknown())
    order.add_item("x")

    assert order.skus == ["unknown", "x"]
