"""Unit of work: event publishing order, rollback and transactional execution."""

from dataclasses import dataclass

import pytest

from platform_core.domain.aggregate import Aggregate
from platform_core.events import DomainEventBase
from platform_core.exceptions import NotFoundException
from platform_persistence_mongo.repository import MongoRepository


@dataclass(frozen=True, kw_only=True)
class OrderPlaced(DomainEventBase):
    pass


@dataclass
class Order(Aggregate[int]):
    id: int
    total: int

    @classmethod
    def place(cls, order_id: int, total: int) -> "Order":
        order = cls(id=order_id, total=total)
        order.add_domain_event(OrderPlaced())
        return order


async def should_publish_events_then_write_then_commit_when_committing(
    context, unit_of_work, publisher, mongo
) -> None:
    order_of_calls: list[str] = []
    repository = MongoRepository(context, Order)
    await repository.add(Order.place(1, 50))

    async def published(events) -> None:
        order_of_calls.append(f"publish:{len(mongo.collection_documents('orders'))}")

    publisher.publish_many.side_effect = published
    await unit_of_work.begin_transaction()

    await unit_of_work.commit()

    assert order_of_calls == ["publish:0"]
    assert len(mongo.collection_documents("orders")) == 1
    assert mongo.sessions[0].events == ["start", "commit", "end"]
    assert unit_of_work.has_active_transaction is False


async def should_hand_the_raised_events_to_the_publisher_when_committing(
    context, unit_of_work, publisher
) -> None:
    repository = MongoRepository(context, Order)
    await repository.add(Order.place(1, 50))

    await unit_of_work.commit()

    (events,) = publisher.publish_many.await_args.args
    assert [type(event) for event in events] == [OrderPlaced]
    assert events[0].aggregate_id == 1


async def should_not_publish_when_there_are_no_events(context, unit_of_work, publisher) -> None:
    await MongoRepository(context, Order).add(Order(id=1, total=1))

    await unit_of_work.commit()

    publisher.publish_many.assert_not_awaited()


async def should_roll_back_and_write_nothing_when_the_publisher_fails(
    context, unit_of_work, publisher, mongo
) -> None:
    await MongoRepository(context, Order).add(Order.place(1, 50))
    publisher.publish_many.side_effect = RuntimeError("handler failed")
    await unit_of_work.begin_transaction()

    with pytest.raises(RuntimeError, match="handler failed"):
        await unit_of_work.commit()

    assert mongo.collection_documents("orders") == []
    assert mongo.sessions[0].events == ["start", "abort", "end"]
    assert context.pending_commands == 0


async def should_roll_back_when_a_write_fails_while_committing(
    context, unit_of_work, mongo
) -> None:
    repository = MongoRepository(context, Order)
    await repository.add(Order(id=1, total=1))
    await repository.update(Order(id=9, total=1))
    await unit_of_work.begin_transaction()

    with pytest.raises(NotFoundException, match="not found"):
        await unit_of_work.commit()

    assert mongo.sessions[0].events == ["start", "abort", "end"]
    assert mongo.collection_documents("orders") == []


async def should_include_commands_queued_by_event_handlers_when_committing(
    context, unit_of_work, publisher, mongo
) -> None:
    repository = MongoRepository(context, Order)
    await repository.add(Order.place(1, 50))

    async def handler(events) -> None:
        await repository.add(Order(id=2, total=0))

    publisher.publish_many.side_effect = handler

    await unit_of_work.commit()

    assert [d["_id"] for d in mongo.collection_documents("orders")] == [1, 2]


async def should_only_collect_events_when_no_publisher_is_configured(
    context, storage, mongo
) -> None:
    from platform_persistence_mongo.unit_of_work import MongoUnitOfWork  # noqa: PLC0415

    unit_of_work = MongoUnitOfWork(context, storage)
    await MongoRepository(context, Order).add(Order.place(1, 50))

    await unit_of_work.commit()

    assert len(mongo.collection_documents("orders")) == 1


async def should_expose_uncommitted_events_when_dequeuing(context, unit_of_work) -> None:
    await MongoRepository(context, Order).add(Order.place(1, 50))

    events = unit_of_work.dequeue_uncommitted_domain_events()

    assert [type(event) for event in events] == [OrderPlaced]
    assert unit_of_work.dequeue_uncommitted_domain_events() == ()


async def should_discard_events_when_rolling_back(context, unit_of_work, storage) -> None:
    await MongoRepository(context, Order).add(Order.place(1, 50))
    unit_of_work.dequeue_uncommitted_domain_events()
    storage.add_events([OrderPlaced()])

    await unit_of_work.rollback()

    assert storage.get_all_uncommitted_events() == ()


async def should_commit_the_action_in_one_transaction_when_executing_transactionally(
    context, unit_of_work, publisher, mongo
) -> None:
    repository = MongoRepository(context, Order)

    async def action() -> str:
        await repository.add(Order.place(1, 50))
        return "placed"

    assert await unit_of_work.execute_transactional(action) == "placed"

    assert len(mongo.collection_documents("orders")) == 1
    assert publisher.publish_many.await_count == 1
    assert mongo.sessions[0].events == ["start", "commit", "end"]


async def should_write_nothing_when_the_transactional_action_fails(
    context, unit_of_work, publisher, mongo
) -> None:
    repository = MongoRepository(context, Order)

    async def action() -> None:
        await repository.add(Order.place(1, 50))
        message = "boom"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="boom"):
        await unit_of_work.execute_transactional(action)

    assert mongo.collection_documents("orders") == []
    publisher.publish_many.assert_not_awaited()


async def should_roll_back_when_publishing_fails_inside_a_transactional_action(
    context, unit_of_work, publisher, mongo
) -> None:
    repository = MongoRepository(context, Order)
    publisher.publish_many.side_effect = RuntimeError("handler failed")

    async def action() -> None:
        await repository.add(Order.place(1, 50))

    with pytest.raises(RuntimeError, match="handler failed"):
        await unit_of_work.execute_transactional(action)

    assert mongo.collection_documents("orders") == []


async def should_store_once_and_publish_one_event_set_per_attempt_when_the_driver_retries(
    make_context, storage, publisher, mongo
) -> None:
    from platform_persistence_mongo.unit_of_work import MongoUnitOfWork  # noqa: PLC0415

    mongo.transient_failures = 1
    context = make_context(mongo)
    unit_of_work = MongoUnitOfWork(context, storage, publisher)
    repository = MongoRepository(context, Order)

    async def action() -> None:
        await repository.add(Order.place(1, 50))

    await unit_of_work.execute_transactional(action)

    assert [d["_id"] for d in mongo.collection_documents("orders")] == [1]
    assert mongo.sessions[0].attempts == 2
    assert publisher.publish_many.await_count == 2
    assert len(publisher.publish_many.await_args.args[0]) == 1


async def should_run_the_action_directly_when_a_transaction_is_already_active(
    unit_of_work, mongo
) -> None:
    await unit_of_work.begin_transaction()

    async def action() -> str:
        return "nested"

    assert await unit_of_work.execute_transactional(action) == "nested"
    assert len(mongo.sessions) == 1
