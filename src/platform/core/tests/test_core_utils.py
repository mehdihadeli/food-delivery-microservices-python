import threading
from collections.abc import Callable
from uuid import UUID

import pytest

from platform_abstractions.commands import Command
from platform_abstractions.queries import Query
from platform_core.exceptions import BadRequestException
from platform_core.generics import response_type_of
from platform_core.guards import (
    against_blank,
    against_empty,
    against_empty_uuid,
    against_negative,
    against_negative_or_zero,
    against_none,
    against_out_of_range,
)
from platform_core.ids import SnowflakeIdGenerator, Uuid7Generator
from platform_core.naming import to_snake_case, underscore
from platform_core.type_mapper import TypeMapper


class OrderCreated:
    pass


class OtherOrderCreated:
    pass


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("OrderCreated", "order_created"),
        ("orderCreated", "order_created"),
        ("HTTPServer", "http_server"),
    ],
)
def should_convert_to_snake_case_when_name_is_camel_case(name: str, expected: str) -> None:
    assert to_snake_case(name) == expected


def should_underscore_type_name_when_building_queue_names() -> None:
    assert underscore(OrderCreated) == "order_created"


def should_register_default_name_when_type_is_first_seen() -> None:
    mapper = TypeMapper()

    name = mapper.name_of(OrderCreated)

    assert name.endswith(".OrderCreated")
    assert mapper.type_of(name) is OrderCreated
    assert mapper.is_registered(OrderCreated)


def should_resolve_custom_name_when_registered_explicitly() -> None:
    mapper = TypeMapper()

    mapper.register(OrderCreated, "orders.created.v1")

    assert mapper.type_of("orders.created.v1") is OrderCreated
    assert mapper.name_of(OrderCreated) == "orders.created.v1"


def should_reject_name_when_it_belongs_to_another_type() -> None:
    mapper = TypeMapper()
    mapper.register(OrderCreated, "shared")

    with pytest.raises(ValueError, match="already registered"):
        mapper.register(OtherOrderCreated, "shared")


def should_not_resolve_unregistered_names_when_looking_up_types() -> None:
    mapper = TypeMapper()

    assert mapper.try_type_of("os.system") is None
    with pytest.raises(KeyError):
        mapper.type_of("os.system")


def should_register_every_subclass_when_scanning_a_base() -> None:
    class Base:
        pass

    class Child(Base):
        pass

    class GrandChild(Child):
        pass

    mapper = TypeMapper()
    mapper.register_subclasses(Base)

    assert mapper.is_registered(Child)
    assert mapper.is_registered(GrandChild)


def should_generate_unique_increasing_ids_when_called_from_many_threads() -> None:
    generator = SnowflakeIdGenerator(worker_id=3)
    ids: list[int] = []
    lock = threading.Lock()

    def work() -> None:
        local = [generator.new_id() for _ in range(2_000)]
        with lock:
            ids.extend(local)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(set(ids)) == 8_000


def should_embed_worker_id_when_generating_snowflake_id() -> None:
    value = SnowflakeIdGenerator(worker_id=5).new_id()

    assert (value >> 12) & 0x3FF == 5


def should_reject_worker_id_when_out_of_range() -> None:
    with pytest.raises(ValueError, match="worker_id"):
        SnowflakeIdGenerator(worker_id=1024)


def should_generate_sortable_uuid7_when_called_repeatedly() -> None:
    generator = Uuid7Generator()

    first, second = generator.new_id(), generator.new_id()

    assert isinstance(first, UUID)
    assert first.version == 7
    assert first < second


def should_return_value_when_guard_passes() -> None:
    assert against_none(1, "x") == 1
    assert against_blank("a", "x") == "a"
    assert against_empty([1], "x") == [1]
    assert against_negative(0, "x") == 0
    assert against_negative_or_zero(1, "x") == 1
    assert against_out_of_range(5, "x", minimum=1, maximum=5) == 5


@pytest.mark.parametrize(
    "call",
    [
        lambda: against_none(None, "x"),
        lambda: against_blank("  ", "x"),
        lambda: against_blank(None, "x"),
        lambda: against_empty([], "x"),
        lambda: against_empty_uuid(UUID(int=0), "x"),
        lambda: against_negative(-1, "x"),
        lambda: against_negative_or_zero(0, "x"),
        lambda: against_out_of_range(6, "x", minimum=1, maximum=5),
    ],
)
def should_raise_bad_request_when_guard_fails(call: Callable[[], object]) -> None:
    with pytest.raises(BadRequestException):
        call()


def should_read_response_type_when_request_extends_query_or_command() -> None:
    class GetNames(Query[list[str]]): ...

    class Rename(Command[int]): ...

    class Derived(GetNames): ...

    assert response_type_of(GetNames) == list[str]
    assert response_type_of(Rename) is int
    assert response_type_of(Derived) == list[str]


def should_return_none_when_request_has_no_declared_response_type() -> None:
    assert response_type_of(object) is None
