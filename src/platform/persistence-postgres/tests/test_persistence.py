"""Repository, query translation, interceptors and unit of work against SQLite."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Self
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from persistence_base import PersistenceTestBase
from sqlalchemy import Boolean, Date, Enum, Integer, String, Uuid, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from platform_abstractions.paging import PageRequest
from platform_abstractions.specification import Field, Specification
from platform_core.domain.aggregate import Aggregate
from platform_core.domain.entity import Entity
from platform_core.domain_events import AggregatesDomainEventsStorage
from platform_core.events import DomainEventBase
from platform_core.exceptions import BadRequestException, ConflictException, NotFoundException
from platform_persistence_postgres.base import AuditMixin, SoftDeleteMixin, VersionMixin
from platform_persistence_postgres.interceptors import (
    DOMAIN_EVENTS_STORAGE_KEY,
    INCLUDE_DELETED_OPTION,
)
from platform_persistence_postgres.query import attribute_for, build_clause, coerce_value
from platform_persistence_postgres.repository import SqlAlchemyRepository
from platform_persistence_postgres.unit_of_work import (
    SessionDomainEventContext,
    SqlAlchemyUnitOfWork,
)

NOW = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)  # matches the clock in conftest.py


class Status(StrEnum):
    ACTIVE = "active"
    RETIRED = "retired"


class Product(AuditMixin, SoftDeleteMixin, PersistenceTestBase):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(50))
    price: Mapped[int] = mapped_column(Integer, default=0)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[Status] = mapped_column(Enum(Status), default=Status.ACTIVE)
    released: Mapped[date | None] = mapped_column(Date, default=None)
    category: Mapped[str | None] = mapped_column(String(50), default=None)
    external_id: Mapped[UUID | None] = mapped_column(Uuid, default=None)


class Note(PersistenceTestBase, Entity[int]):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    body: Mapped[str] = mapped_column(String(50))


@dataclass(frozen=True, kw_only=True)
class OrderPlaced(DomainEventBase):
    pass


@dataclass(frozen=True, kw_only=True)
class CustomerChanged(DomainEventBase):
    customer: str


class Order(VersionMixin, AuditMixin, Aggregate[str], PersistenceTestBase):
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    customer: Mapped[str] = mapped_column(String(50))

    @classmethod
    def place(cls, order_id: str, customer: str) -> Self:
        order = cls(id=order_id, customer=customer)
        order.add_domain_event(OrderPlaced())
        return order

    def rename(self, customer: str) -> None:
        self.customer = customer
        self.add_domain_event(CustomerChanged(customer=customer))


def _naive(value: datetime | None) -> datetime | None:
    """SQLite drops the time zone; compare wall-clock values."""
    return value.replace(tzinfo=None) if value is not None else None


def _product(product_id: int, name: str, price: int, **values: object) -> Product:
    return Product(id=product_id, name=name, price=price, **values)


async def _seed(session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork) -> None:
    session.add_all(
        [
            _product(1, "Green Tea", 10, category="drink", released=date(2024, 1, 10)),
            _product(2, "Black Tea", 12, category="drink", released=date(2024, 3, 1)),
            _product(3, "Biscuit", 5, category="snack", in_stock=False),
            _product(4, "Chocolate", 20, category="snack", status=Status.RETIRED),
            _product(5, "100% Juice", 15),
        ]
    )
    await unit_of_work.commit()


def _repository(session: AsyncSession, *, include_deleted: bool = False) -> SqlAlchemyRepository:
    return SqlAlchemyRepository(session, Product, include_deleted=include_deleted)


# --- value coercion and criteria translation -------------------------------------------------


@pytest.mark.parametrize(
    ("field_name", "raw", "expected"),
    [
        ("price", "12", 12),
        ("in_stock", "true", True),
        ("in_stock", "No", False),
        ("released", "2024-02-03", date(2024, 2, 3)),
        ("status", "retired", Status.RETIRED),
        ("status", "RETIRED", Status.RETIRED),
        (
            "external_id",
            "12345678-1234-5678-1234-567812345678",
            UUID(int=0x12345678123456781234567812345678),
        ),
        ("created", "2024-02-03T04:05:06+00:00", datetime(2024, 2, 3, 4, 5, 6, tzinfo=UTC)),
        ("name", "text", "text"),
    ],
)
def should_convert_text_to_column_type_when_coercing_filter_value(
    field_name: str, raw: str, expected: object
) -> None:
    assert coerce_value(attribute_for(Product, field_name), raw) == expected


@pytest.mark.parametrize(
    ("field_name", "raw"),
    [("price", "abc"), ("in_stock", "maybe"), ("released", "yesterday"), ("status", "unknown")],
)
def should_raise_bad_request_when_value_does_not_fit_column(field_name: str, raw: str) -> None:
    with pytest.raises(BadRequestException):
        coerce_value(attribute_for(Product, field_name), raw)


def should_keep_value_when_it_already_has_the_column_type() -> None:
    attribute = attribute_for(Product, "price")

    assert coerce_value(attribute, 7) == 7
    assert coerce_value(attribute, None) is None


def should_raise_bad_request_when_field_is_not_a_mapped_column() -> None:
    with pytest.raises(BadRequestException, match="Unknown field"):
        attribute_for(Product, "__class__")


def should_raise_bad_request_when_text_matching_targets_a_number() -> None:
    with pytest.raises(BadRequestException, match="Text matching"):
        build_clause(Product, Field("price").contains("1"))


def should_raise_bad_request_when_ordering_comparison_uses_null() -> None:
    with pytest.raises(BadRequestException, match="null"):
        build_clause(Product, Field("price").gt(None))


# --- repository ------------------------------------------------------------------------------


async def should_find_entity_by_id_when_it_was_committed(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)

    found = await _repository(session).find_by_id(2)
    missing = await _repository(session).find_by_id(99)

    assert found is not None
    assert found.name == "Black Tea"
    assert missing is None


async def should_filter_and_sort_when_specification_is_given(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    specification = (
        Specification[Product]().where(Field("price").ge(10)).order_by("price", descending=True)
    )

    found = await _repository(session).find(specification)

    assert [item.name for item in found] == ["Chocolate", "100% Juice", "Black Tea", "Green Tea"]


async def should_apply_window_when_specification_has_skip_and_take(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    specification = Specification[Product]().order_by("id").window(skip=1, take=2)

    found = await _repository(session).find(specification)

    assert [item.id for item in found] == [2, 3]


async def should_combine_conditions_when_criteria_use_boolean_operators(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    criteria = (Field("category").eq("snack") | Field("category").is_null()) & ~Field(
        "in_stock"
    ).eq(False)  # noqa: FBT003
    specification = Specification[Product](criteria=criteria).order_by("id")

    found = await _repository(session).find(specification)

    assert [item.id for item in found] == [4, 5]


async def should_match_literally_when_text_contains_wildcard_characters(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)

    found = await _repository(session).find(
        Specification[Product](criteria=Field("name").contains("%"))
    )

    assert [item.id for item in found] == [5]


async def should_match_prefix_suffix_and_membership_when_using_text_operators(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    repository = _repository(session)

    starts = await repository.find(Specification[Product](criteria=Field("name").starts_with("Bl")))
    ends = await repository.find(Specification[Product](criteria=Field("name").ends_with("Tea")))
    inside = await repository.find(Specification[Product](criteria=Field("id").is_in([1, 5])))
    outside = await repository.find(Specification[Product](criteria=Field("id").not_in([1, 2, 3])))

    assert [item.id for item in starts] == [2]
    assert {item.id for item in ends} == {1, 2}
    assert {item.id for item in inside} == {1, 5}
    assert {item.id for item in outside} == {4, 5}


async def should_return_none_when_no_entity_matches_find_one(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    repository = _repository(session)

    hit = await repository.find_one(Specification[Product](criteria=Field("name").eq("Biscuit")))
    miss = await repository.find_one(Specification[Product](criteria=Field("name").eq("Nope")))

    assert hit is not None
    assert hit.id == 3
    assert miss is None


async def should_count_and_report_existence_when_specification_is_optional(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    repository = _repository(session)
    cheap = Specification[Product](criteria=Field("price").lt(10))

    assert await repository.count() == 5
    assert await repository.count(cheap) == 1
    assert await repository.exists(cheap)
    assert not await repository.exists(Specification[Product](criteria=Field("price").gt(100)))
    assert await repository.exists()


async def should_return_all_entities_ordered_by_id_when_getting_all(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)

    items = await _repository(session).get_all()

    assert [item.id for item in items] == [1, 2, 3, 4, 5]


async def should_return_requested_page_when_filters_and_sorts_are_given(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    request = PageRequest(page=2, page_size=2, filters="price>=10", sorts="-price")

    page = await _repository(session).get_by_page_filter(request)

    assert page.total_items == 4
    assert page.total_pages == 2
    assert [item.name for item in page.items] == ["Black Tea", "Green Tea"]
    assert page.has_previous
    assert not page.has_next


async def should_combine_specification_with_request_filters_when_paging(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    specification = Specification[Product](criteria=Field("category").eq("drink"))

    page = await _repository(session).get_by_page_filter(
        PageRequest(filters="name@=Black"), specification
    )

    assert [item.id for item in page.items] == [2]
    assert page.total_items == 1


async def should_use_specification_sorts_when_request_has_none(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    specification = Specification[Product]().order_by("price", descending=True)

    page = await _repository(session).get_by_page_filter(PageRequest(page_size=2), specification)

    assert [item.id for item in page.items] == [4, 5]


async def should_order_ties_by_id_when_sorting_pages(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)

    first = await _repository(session).get_by_page_filter(
        PageRequest(page=1, page_size=2, sorts="-category")
    )
    second = await _repository(session).get_by_page_filter(
        PageRequest(page=2, page_size=2, sorts="-category")
    )

    assert [item.id for item in first.items] == [3, 4]
    assert [item.id for item in second.items] == [1, 2]


@pytest.mark.parametrize(
    ("filters", "sorts"),
    [("secret==1", None), ("price>=abc", None), (None, "missing"), ("name@=", "bad field")],
)
async def should_raise_bad_request_when_page_request_is_invalid(
    session: AsyncSession, filters: str | None, sorts: str | None
) -> None:
    with pytest.raises(BadRequestException):
        await _repository(session).get_by_page_filter(PageRequest(filters=filters, sorts=sorts))


async def should_persist_entities_when_adding_and_committing(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    repository = _repository(session)
    await repository.add(_product(1, "One", 1))
    await repository.add_range([_product(2, "Two", 2), _product(3, "Three", 3)])
    await unit_of_work.commit()

    async with session_factory() as other:
        assert await _repository(other).count() == 3


async def should_update_detached_entity_when_it_is_merged(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    repository = _repository(session)
    detached = await repository.find_by_id(1)
    assert detached is not None
    session.expunge(detached)
    detached.name = "Renamed"

    merged = await repository.update(detached)
    await unit_of_work.commit()

    reloaded = await repository.find_by_id(1)
    assert reloaded is merged
    assert reloaded.name == "Renamed"


async def should_update_tracked_entity_when_it_is_changed(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    repository = _repository(session)
    product = await repository.find_by_id(3)
    assert product is not None
    product.price = 6

    returned = await repository.update(product)
    await unit_of_work.commit()

    assert returned.price == 6


async def should_raise_not_found_when_deleting_unknown_id(session: AsyncSession) -> None:
    with pytest.raises(NotFoundException, match="99"):
        await _repository(session).delete_by_id(99)


# --- soft delete -----------------------------------------------------------------------------


async def should_flag_row_instead_of_removing_it_when_deleting(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    repository = _repository(session)

    await repository.delete_by_id(1)
    await unit_of_work.commit()

    assert await repository.find_by_id(1) is None
    assert await repository.count() == 4
    raw = await session.execute(text("select is_deleted from product where id = 1"))
    assert raw.scalar_one() == 1


async def should_return_flagged_rows_when_including_deleted(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    await _repository(session).delete_range(await _repository(session).find(Specification()))
    await unit_of_work.commit()

    visible = await _repository(session).count()
    everything = await _repository(session, include_deleted=True).count()
    revived = await _repository(session, include_deleted=True).find_by_id(1)

    assert visible == 0
    assert everything == 5
    assert revived is not None
    assert revived.is_deleted is True


async def should_hide_flagged_rows_from_plain_selects_when_option_is_absent(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    await _repository(session).delete_by_id(2)
    await unit_of_work.commit()

    hidden = (await session.scalars(select(Product))).all()
    shown = (
        await session.scalars(select(Product), execution_options={INCLUDE_DELETED_OPTION: True})
    ).all()

    assert len(hidden) == 4
    assert len(shown) == 5


async def should_mark_new_rows_as_not_deleted_when_flag_is_unset(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    product = _product(1, "One", 1, is_deleted=None)
    session.add(product)

    await unit_of_work.commit()

    assert product.is_deleted is False


# --- audit and id generation -----------------------------------------------------------------


async def should_stamp_creation_audit_when_entity_is_inserted(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    product = _product(1, "One", 1)
    session.add(product)

    await unit_of_work.commit()

    assert _naive(product.created) == _naive(NOW)
    assert product.created_by == "alice"
    assert product.last_modified is None


async def should_stamp_modification_audit_when_entity_changes(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    current_user: dict[str, str | None],
) -> None:
    await _seed(session, unit_of_work)
    current_user["value"] = "bob"
    product = await _repository(session).find_by_id(1)
    assert product is not None

    product.price = 11
    await unit_of_work.commit()

    assert _naive(product.last_modified) == _naive(NOW)
    assert product.last_modified_by == "bob"
    assert product.created_by == "alice"


async def should_not_stamp_modification_when_values_are_unchanged(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await _seed(session, unit_of_work)
    product = await _repository(session).find_by_id(1)
    assert product is not None

    product.name = product.name
    await unit_of_work.commit()

    assert product.last_modified is None


async def should_leave_creator_empty_when_no_user_is_signed_in(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    current_user: dict[str, str | None],
) -> None:
    current_user["value"] = None
    product = _product(1, "One", 1)
    session.add(product)

    await unit_of_work.commit()

    assert product.created_by is None


async def should_generate_ids_only_when_entity_has_none(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    generated = Note(body="a")
    explicit = Note(id=7, body="b")
    session.add_all([generated, explicit])

    await unit_of_work.commit()

    assert generated.id == 1000
    assert explicit.id == 7


# --- aggregates, versions and events ---------------------------------------------------------


async def should_publish_events_and_start_version_when_aggregate_is_created(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    publisher: AsyncMock,
) -> None:
    order = Order.place(str(uuid4()), "ada")
    session.add(order)

    await unit_of_work.commit()

    published = publisher.publish_many.await_args.args[0]
    assert [type(item) for item in published] == [OrderPlaced]
    assert published[0].aggregate_id == order.id
    assert published[0].aggregate_sequence_number == 0
    assert order.original_version == 0
    assert not order.has_uncommitted_domain_events()


async def should_bump_version_once_when_several_events_are_raised_together(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork, publisher: AsyncMock
) -> None:
    order = Order.place(str(uuid4()), "ada")
    order.rename("grace")
    session.add(order)

    await unit_of_work.commit()

    published = publisher.publish_many.await_args.args[0]
    assert [item.aggregate_sequence_number for item in published] == [0, 1]
    assert order.original_version == 0


async def should_increase_version_on_every_commit_when_events_keep_coming(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork, publisher: AsyncMock
) -> None:
    order = Order.place(str(uuid4()), "ada")
    session.add(order)
    await unit_of_work.commit()

    order.rename("grace")
    await unit_of_work.commit()

    assert order.original_version == 1
    assert publisher.publish_many.await_count == 2
    second = publisher.publish_many.await_args.args[0]
    assert second[0].aggregate_sequence_number == 1


async def should_keep_version_when_aggregate_changes_without_events(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork, publisher: AsyncMock
) -> None:
    order = Order.place(str(uuid4()), "ada")
    session.add(order)
    await unit_of_work.commit()
    publisher.publish_many.reset_mock()

    order.customer = "grace"
    await unit_of_work.commit()

    assert order.original_version == 0
    publisher.publish_many.assert_not_awaited()


async def should_raise_conflict_when_another_session_changed_the_aggregate(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    order_id = str(uuid4())
    first_storage = AggregatesDomainEventsStorage()
    second_storage = AggregatesDomainEventsStorage()
    async with (
        session_factory(info={DOMAIN_EVENTS_STORAGE_KEY: first_storage}) as first,
        session_factory(info={DOMAIN_EVENTS_STORAGE_KEY: second_storage}) as second,
    ):
        first.add(Order.place(order_id, "ada"))
        await SqlAlchemyUnitOfWork(first, first_storage).commit()
        left = await first.get(Order, order_id)
        right = await second.get(Order, order_id)
        assert left is not None
        assert right is not None

        left.rename("grace")
        await SqlAlchemyUnitOfWork(first, first_storage).commit()
        right.rename("linus")

        with pytest.raises(ConflictException):
            await SqlAlchemyUnitOfWork(second, second_storage).commit()


async def should_read_events_from_tracked_aggregates_when_session_has_no_storage(
    session_factory: async_sessionmaker[AsyncSession],
    publisher: AsyncMock,
) -> None:
    async with session_factory() as bare:
        order = Order.place(str(uuid4()), "ada")
        bare.add(order)

        await SqlAlchemyUnitOfWork(bare, AggregatesDomainEventsStorage(), publisher).commit()

    published = publisher.publish_many.await_args.args[0]
    assert [type(item) for item in published] == [OrderPlaced]


async def should_dequeue_events_from_tracked_aggregates_when_using_session_context(
    session: AsyncSession,
) -> None:
    order = Order.place(str(uuid4()), "ada")
    session.add(order)
    await session.flush()
    order.rename("grace")

    context = SessionDomainEventContext(session)

    assert [type(item) for item in context.dequeue_uncommitted_domain_events()] == [CustomerChanged]
    assert context.dequeue_uncommitted_domain_events() == ()


# --- unit of work ----------------------------------------------------------------------------


async def should_commit_without_publishing_when_no_publisher_is_configured(
    session: AsyncSession,
    storage: AggregatesDomainEventsStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    unit_of_work = SqlAlchemyUnitOfWork(session, storage)
    session.add(Order.place(str(uuid4()), "ada"))

    await unit_of_work.commit()

    async with session_factory() as other:
        assert len((await other.scalars(select(Order))).all()) == 1


async def should_roll_back_when_publishing_fails(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    publisher: AsyncMock,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    publisher.publish_many.side_effect = RuntimeError("handler failed")
    session.add(Order.place(str(uuid4()), "ada"))

    with pytest.raises(RuntimeError, match="handler failed"):
        await unit_of_work.commit()

    async with session_factory() as other:
        assert (await other.scalars(select(Order))).all() == []


async def should_commit_and_return_result_when_transactional_action_succeeds(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async def action() -> str:
        session.add(_product(1, "One", 1))
        return "done"

    result = await unit_of_work.execute_transactional(action)

    assert result == "done"
    assert not unit_of_work.has_active_transaction
    async with session_factory() as other:
        assert await _repository(other).count() == 1


async def should_roll_back_when_transactional_action_raises(
    session: AsyncSession,
    unit_of_work: SqlAlchemyUnitOfWork,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async def action() -> None:
        session.add(_product(1, "One", 1))
        await session.flush()
        message = "nope"
        raise ValueError(message)

    with pytest.raises(ValueError, match="nope"):
        await unit_of_work.execute_transactional(action)

    async with session_factory() as other:
        assert await _repository(other).count() == 0


async def should_leave_commit_to_outer_owner_when_transaction_is_already_active(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    await unit_of_work.begin_transaction()
    await unit_of_work.begin_transaction()

    async def action() -> int:
        session.add(_product(1, "One", 1))
        return 1

    assert await unit_of_work.execute_transactional(action) == 1
    assert unit_of_work.has_active_transaction
    assert unit_of_work.session is session

    await unit_of_work.rollback()
    assert not unit_of_work.has_active_transaction


async def should_repeat_transaction_when_failure_is_transient(
    session: AsyncSession, unit_of_work: SqlAlchemyUnitOfWork
) -> None:
    attempts: list[int] = []

    async def action() -> str:
        attempts.append(1)
        if len(attempts) == 1:
            statement = "select 1"
            lost = Exception("lost")
            raise OperationalError(statement, None, lost, connection_invalidated=True)
        session.add(_product(1, "One", 1))
        return "ok"

    assert await unit_of_work.execute_transactional(action) == "ok"
    assert len(attempts) == 2


async def should_not_repeat_transaction_when_failure_is_not_transient(
    unit_of_work: SqlAlchemyUnitOfWork,
) -> None:
    attempts: list[int] = []

    async def action() -> None:
        attempts.append(1)
        message = "bad"
        raise ValueError(message)

    with pytest.raises(ValueError, match="bad"):
        await unit_of_work.execute_transactional(action)

    assert len(attempts) == 1
