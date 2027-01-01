"""Repository behavior on the fake client: queued writes, reads, paging and errors."""

from dataclasses import dataclass

import pytest

from platform_abstractions.paging import PageRequest
from platform_abstractions.specification import Field, Specification
from platform_core.exceptions import BadRequestException, NotFoundException
from platform_persistence_mongo.context import MongoDbContext
from platform_persistence_mongo.repository import MongoRepository


@dataclass
class Product:
    id: int
    name: str
    price: int
    category: str = "tea"


def _repository(context: MongoDbContext) -> MongoRepository[Product, int]:
    return MongoRepository(context, Product)


async def _seed(context: MongoDbContext, count: int = 5) -> MongoRepository[Product, int]:
    repository = _repository(context)
    await repository.add_range(
        Product(id=i, name=f"product {i}", price=i * 10, category="even" if i % 2 == 0 else "odd")
        for i in range(1, count + 1)
    )
    await context.save_changes()
    return repository


def should_name_the_collection_after_the_pluralized_type_when_none_is_given(context) -> None:
    assert _repository(context).collection_name == "products"


async def should_use_the_given_collection_when_a_name_is_passed(context, mongo) -> None:
    repository = MongoRepository(context, Product, collection_name="items")

    await repository.add(Product(id=1, name="a", price=1))
    await context.save_changes()

    assert [d["_id"] for d in mongo.collection_documents("items")] == [1]


async def should_not_write_until_changes_are_saved_when_adding(context, mongo) -> None:
    repository = _repository(context)

    await repository.add(Product(id=1, name="a", price=1))

    assert mongo.collection_documents("products") == []
    assert context.pending_commands == 1
    await context.save_changes()
    assert mongo.collection_documents("products") == [
        {"_id": 1, "name": "a", "price": 1, "category": "tea"}
    ]


async def should_store_the_state_at_save_time_when_the_entity_changes_after_adding(
    context, mongo
) -> None:
    repository = _repository(context)
    product = await repository.add(Product(id=1, name="a", price=1))

    product.name = "renamed"
    await context.save_changes()

    assert mongo.collection_documents("products")[0]["name"] == "renamed"


async def should_return_the_entity_when_finding_by_id(context) -> None:
    repository = await _seed(context)

    expected = Product(id=3, name="product 3", price=30, category="odd")
    assert await repository.find_by_id(3) == expected


async def should_return_none_when_the_id_does_not_exist(context) -> None:
    repository = await _seed(context)

    assert await repository.find_by_id(99) is None


async def should_return_matching_entities_in_order_when_finding_with_a_specification(
    context,
) -> None:
    repository = await _seed(context)
    specification = (
        Specification[Product]()
        .where(Field("category").eq("odd"))
        .order_by("price", descending=True)
    )

    found = await repository.find(specification)

    assert [p.id for p in found] == [5, 3, 1]


async def should_apply_skip_and_take_when_the_specification_has_a_window(context) -> None:
    repository = await _seed(context)

    found = await repository.find(Specification[Product]().window(skip=1, take=2))

    assert [p.id for p in found] == [2, 3]


async def should_return_the_first_match_when_finding_one(context) -> None:
    repository = await _seed(context)

    found = await repository.find_one(Specification[Product]().where(Field("price").gt(20)))

    assert found is not None
    assert found.id == 3


async def should_return_none_when_nothing_matches_find_one(context) -> None:
    repository = await _seed(context)

    assert await repository.find_one(Specification[Product]().where(Field("price").gt(999))) is None


async def should_return_everything_in_id_order_when_getting_all(context) -> None:
    repository = await _seed(context)

    assert [p.id for p in await repository.get_all()] == [1, 2, 3, 4, 5]


async def should_count_and_check_existence_when_using_a_specification(context) -> None:
    repository = await _seed(context)
    even = Specification[Product]().where(Field("category").eq("even"))
    none = Specification[Product]().where(Field("category").eq("none"))

    assert await repository.count() == 5
    assert await repository.count(even) == 2
    assert await repository.exists() is True
    assert await repository.exists(even) is True
    assert await repository.exists(none) is False


async def should_return_one_page_with_totals_when_paging(context) -> None:
    repository = await _seed(context)

    page = await repository.get_by_page_filter(PageRequest(page=2, page_size=2, sorts="-price"))

    assert [p.id for p in page.items] == [3, 2]
    assert page.total_items == 5
    assert page.page == 2
    assert page.page_size == 2


async def should_filter_and_count_before_paging_when_the_request_has_filters(context) -> None:
    repository = await _seed(context)

    page = await repository.get_by_page_filter(
        PageRequest(page=1, page_size=10, filters="price>=20,category==odd")
    )

    assert [p.id for p in page.items] == [3, 5]
    assert page.total_items == 2


async def should_combine_the_specification_with_request_filters_when_paging(context) -> None:
    repository = await _seed(context)
    specification = Specification[Product]().where(Field("category").eq("even"))

    page = await repository.get_by_page_filter(
        PageRequest(page=1, page_size=10, filters="price>10"), specification
    )

    assert [p.id for p in page.items] == [2, 4]


async def should_use_the_specification_order_when_the_request_has_no_sorts(context) -> None:
    repository = await _seed(context)
    specification = Specification[Product]().order_by("price", descending=True)

    page = await repository.get_by_page_filter(PageRequest(page=1, page_size=2), specification)

    assert [p.id for p in page.items] == [5, 4]


async def should_reject_unknown_fields_when_the_page_request_names_one(context) -> None:
    repository = await _seed(context)

    with pytest.raises(BadRequestException):
        await repository.get_by_page_filter(PageRequest(page=1, page_size=2, filters="colour==red"))


async def should_replace_the_document_when_updating(context, mongo) -> None:
    repository = await _seed(context)
    product = await repository.find_by_id(2)
    assert product is not None

    product.price = 999
    await repository.update(product)
    await context.save_changes()

    stored = await repository.find_by_id(2)
    assert stored is not None
    assert stored.price == 999
    assert len(mongo.collection_documents("products")) == 5


async def should_fail_on_save_when_the_updated_document_does_not_exist(context) -> None:
    repository = _repository(context)

    await repository.update(Product(id=42, name="ghost", price=1))

    with pytest.raises(NotFoundException, match="'42' not found"):
        await context.save_changes()


async def should_remove_the_document_when_deleting(context) -> None:
    repository = await _seed(context)
    product = await repository.find_by_id(1)
    assert product is not None

    await repository.delete(product)
    await context.save_changes()

    assert await repository.find_by_id(1) is None
    assert await repository.count() == 4


async def should_remove_all_given_documents_when_deleting_a_range(context) -> None:
    repository = await _seed(context)
    products = [p for p in await repository.get_all() if p.id in (1, 2)]

    await repository.delete_range(products)
    await context.save_changes()

    assert [p.id for p in await repository.get_all()] == [3, 4, 5]


async def should_queue_nothing_when_deleting_an_empty_range(context) -> None:
    repository = _repository(context)

    await repository.delete_range([])

    assert context.pending_commands == 0


async def should_remove_the_document_when_deleting_by_id(context) -> None:
    repository = await _seed(context)

    await repository.delete_by_id(5)
    await context.save_changes()

    assert await repository.find_by_id(5) is None


async def should_raise_not_found_when_deleting_an_unknown_id(context) -> None:
    repository = await _seed(context)

    with pytest.raises(NotFoundException, match="'99' not found"):
        await repository.delete_by_id(99)


async def should_run_writes_in_the_order_they_were_queued_when_saving(context) -> None:
    repository = _repository(context)
    product = Product(id=1, name="a", price=1)

    await repository.add(product)
    product.name = "b"
    await repository.update(product)
    await repository.delete(product)
    await repository.add(Product(id=1, name="again", price=2))
    await context.save_changes()

    stored = await repository.find_by_id(1)
    assert stored is not None
    assert stored.name == "again"


async def should_read_and_write_in_the_transaction_session_when_one_is_active(
    context, mongo
) -> None:
    repository = _repository(context)
    await context.begin_transaction()
    session = context.session

    await repository.add(Product(id=1, name="a", price=1))
    await context.save_changes()
    await repository.find_by_id(1)
    await repository.count()

    assert session is not None
    assert [name for name, used in mongo.calls if used is session] == [
        "insert_one",
        "find_one",
        "count_documents",
    ]


async def should_read_without_a_session_when_no_transaction_is_active(context, mongo) -> None:
    repository = await _seed(context)
    mongo.calls.clear()

    await repository.find_by_id(1)

    assert mongo.calls == [("find_one", None)]


def should_reject_entity_types_that_are_not_models_when_creating_a_repository(context) -> None:
    with pytest.raises(TypeError):
        MongoRepository(context, dict)
