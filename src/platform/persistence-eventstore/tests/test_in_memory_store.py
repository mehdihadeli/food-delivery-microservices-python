"""The in-memory event store and the aggregate store built on it."""

import asyncio
from dataclasses import dataclass
from typing import cast
from uuid import UUID, uuid4

import pytest

from platform_abstractions.messages import StreamEventEnvelope, StreamEventMetadata
from platform_abstractions.persistence import ExpectedStreamVersion
from platform_core.domain.aggregate import EventSourcedAggregate, applies
from platform_core.domain_events import AggregatesDomainEventsStorage
from platform_core.events import DomainEventBase
from platform_core.exceptions import NotFoundException
from platform_core.type_mapper import default_type_mapper
from platform_persistence_eventstore.aggregate_store import EventStoreAggregateStore
from platform_persistence_eventstore.errors import WrongExpectedVersionException
from platform_persistence_eventstore.in_memory import InMemoryEventStore


@dataclass(frozen=True, kw_only=True)
class AccountOpened(DomainEventBase):
    account_id: UUID


@dataclass(frozen=True, kw_only=True)
class MoneyDeposited(DomainEventBase):
    amount: int


default_type_mapper.register_all([AccountOpened, MoneyDeposited])


class Account(EventSourcedAggregate[UUID]):
    # Loading creates aggregates without calling `__init__`, so state needs class-level defaults.
    balance: int = 0

    @classmethod
    def open(cls, account_id: UUID) -> "Account":
        account = cls()
        account.apply_event(AccountOpened(account_id=account_id))
        return account

    def deposit(self, amount: int) -> None:
        self.apply_event(MoneyDeposited(amount=amount))

    @applies(AccountOpened)
    def _on_opened(self, event: AccountOpened) -> None:
        self.id = event.account_id

    @applies(MoneyDeposited)
    def _on_deposited(self, event: MoneyDeposited) -> None:
        self.balance += event.amount


def deposit_envelope(amount: int, position: int = 0) -> StreamEventEnvelope[object]:
    event = MoneyDeposited(amount=amount)
    return StreamEventEnvelope(
        data=event,
        metadata=StreamEventMetadata(event_id=str(event.event_id), stream_position=position),
    )


async def should_report_a_new_revision_when_appending_to_a_missing_stream(
    store: InMemoryEventStore,
) -> None:
    result = await store.append_events(
        "s-1", [deposit_envelope(1), deposit_envelope(2)], ExpectedStreamVersion.NO_STREAM
    )

    assert result.next_expected_version == 1
    assert result.log_position == 1
    assert await store.stream_exists("s-1")
    assert not await store.stream_exists("s-2")


async def should_read_events_back_in_order_when_the_stream_has_events(
    store: InMemoryEventStore,
) -> None:
    await store.append_events("s-1", [deposit_envelope(1), deposit_envelope(2)])

    envelopes = await store.get_stream_events("s-1")

    assert [cast("MoneyDeposited", envelope.data).amount for envelope in envelopes] == [1, 2]
    assert [envelope.metadata.stream_position for envelope in envelopes] == [0, 1]


async def should_honor_from_version_and_max_count_when_reading(store: InMemoryEventStore) -> None:
    await store.append_events("s-1", [deposit_envelope(n) for n in range(5)])

    envelopes = await store.get_stream_events("s-1", from_version=1, max_count=2)

    assert [envelope.metadata.stream_position for envelope in envelopes] == [1, 2]


async def should_raise_not_found_when_reading_a_missing_stream(store: InMemoryEventStore) -> None:
    with pytest.raises(NotFoundException):
        await store.get_stream_events("missing")


async def should_raise_when_no_stream_is_expected_but_it_exists(store: InMemoryEventStore) -> None:
    await store.append_events("s-1", [deposit_envelope(1)])

    with pytest.raises(WrongExpectedVersionException) as caught:
        await store.append_events("s-1", [deposit_envelope(2)], ExpectedStreamVersion.NO_STREAM)

    assert caught.value.stream_id == "s-1"


async def should_append_when_the_exact_revision_matches(store: InMemoryEventStore) -> None:
    await store.append_events("s-1", [deposit_envelope(1)])

    result = await store.append_events("s-1", [deposit_envelope(2)], ExpectedStreamVersion.exact(0))

    assert result.next_expected_version == 1


async def should_raise_when_the_exact_revision_is_stale(store: InMemoryEventStore) -> None:
    await store.append_events("s-1", [deposit_envelope(1), deposit_envelope(2)])

    with pytest.raises(WrongExpectedVersionException):
        await store.append_events("s-1", [deposit_envelope(3)], ExpectedStreamVersion.exact(0))
    assert len(await store.get_stream_events("s-1")) == 2


async def should_raise_when_a_revision_is_expected_but_the_stream_is_missing(
    store: InMemoryEventStore,
) -> None:
    with pytest.raises(WrongExpectedVersionException):
        await store.append_events("s-1", [deposit_envelope(1)], ExpectedStreamVersion.exact(0))


async def should_deliver_history_then_new_events_when_subscribing_to_all(
    store: InMemoryEventStore,
) -> None:
    await store.append_events("a", [deposit_envelope(1)])
    await store.append_events("b", [deposit_envelope(2)])
    received: list[int] = []

    async def consume() -> None:
        async for recorded in store.subscribe_all():
            received.append(recorded.commit_position)
            if len(received) == 3:
                return

    task = asyncio.create_task(consume())
    await asyncio.sleep(0.01)
    await store.append_events("a", [deposit_envelope(3)])
    await asyncio.wait_for(task, timeout=2)

    assert received == [0, 1, 2]


async def should_start_after_the_position_when_subscribing_with_a_checkpoint(
    store: InMemoryEventStore,
) -> None:
    await store.append_events("a", [deposit_envelope(n) for n in range(3)])

    async for recorded in store.subscribe_all(after_position=1):
        assert recorded.commit_position == 2
        break


async def should_rebuild_the_aggregate_when_loading_a_stored_one(
    store: InMemoryEventStore,
) -> None:
    aggregates = EventStoreAggregateStore(store, AggregatesDomainEventsStorage())
    account = Account.open(uuid4())
    account.deposit(10)
    account.deposit(5)
    await aggregates.store(account)

    loaded = await aggregates.get(Account, account.id)

    assert loaded is not None
    assert loaded.id == account.id
    assert loaded.balance == 15
    assert loaded.current_version == 2
    assert loaded.original_version == 2


async def should_return_none_when_the_aggregate_does_not_exist(store: InMemoryEventStore) -> None:
    aggregates = EventStoreAggregateStore(store, AggregatesDomainEventsStorage())

    assert await aggregates.get(Account, uuid4()) is None
    assert not await aggregates.exists(Account, uuid4())


async def should_report_existence_when_the_aggregate_was_stored(store: InMemoryEventStore) -> None:
    aggregates = EventStoreAggregateStore(store, AggregatesDomainEventsStorage())
    account = Account.open(uuid4())
    await aggregates.store(account)

    assert await aggregates.exists(Account, account.id)


async def should_move_queued_events_to_the_request_storage_when_storing() -> None:
    store = InMemoryEventStore()
    storage = AggregatesDomainEventsStorage()
    aggregates = EventStoreAggregateStore(store, storage)
    account = Account.open(uuid4())
    account.deposit(1)

    await aggregates.store(account)

    assert [type(event) for event in storage.get_all_uncommitted_events()] == [
        AccountOpened,
        MoneyDeposited,
    ]
    assert account.get_uncommitted_domain_events() == ()


async def should_append_only_new_events_when_storing_a_loaded_aggregate(
    store: InMemoryEventStore,
) -> None:
    aggregates = EventStoreAggregateStore(store, AggregatesDomainEventsStorage())
    account = Account.open(uuid4())
    await aggregates.store(account)
    loaded = await aggregates.get(Account, account.id)
    assert loaded is not None
    loaded.deposit(7)

    result = await aggregates.store(loaded)

    assert result.next_expected_version == 1
    again = await aggregates.get(Account, account.id)
    assert again is not None
    assert again.balance == 7


async def should_raise_a_conflict_when_two_writers_change_the_same_aggregate(
    store: InMemoryEventStore,
) -> None:
    aggregates = EventStoreAggregateStore(store, AggregatesDomainEventsStorage())
    account = Account.open(uuid4())
    await aggregates.store(account)
    first = await aggregates.get(Account, account.id)
    second = await aggregates.get(Account, account.id)
    assert first is not None
    assert second is not None
    first.deposit(1)
    second.deposit(2)
    await aggregates.store(first)

    with pytest.raises(WrongExpectedVersionException):
        await aggregates.store(second)


async def should_use_the_given_expected_version_when_one_is_passed(
    store: InMemoryEventStore,
) -> None:
    aggregates = EventStoreAggregateStore(store, AggregatesDomainEventsStorage())
    account = Account.open(uuid4())
    await aggregates.store(account)
    account.deposit(3)

    result = await aggregates.store(account, ExpectedStreamVersion.ANY)

    assert result.next_expected_version == 1
