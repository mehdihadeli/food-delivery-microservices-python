"""MongoDB implementation of the platform `Repository` contract."""

from collections.abc import Iterable, Sequence
from logging import getLogger
from typing import Any

from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.collection import AsyncCollection

from platform_abstractions.paging import PageList, PageRequest
from platform_abstractions.specification import Sort, Specification
from platform_core.exceptions import NotFoundException
from platform_core.page_filters import parse_filters, parse_sorts
from platform_persistence_mongo.codec import (
    ID_ELEMENT,
    EntityCodec,
    collection_name_for,
)
from platform_persistence_mongo.context import MongoDbContext
from platform_persistence_mongo.query import build_filter, build_sort

logger = getLogger(__name__)


class MongoRepository[TEntity, TId]:
    """Repository over one collection.

    Reads go straight to the database (inside the transaction when one is active). `add`,
    `update` and `delete` only queue their command on the context; the unit of work writes
    them on commit, in the order they were queued.

    Args:
        context: The request-scoped context.
        entity_type: A dataclass or pydantic model.
        id_field: Name of the identity attribute, stored as ``_id``.
        collection_name: Defaults to the pluralized snake_case type name.
    """

    def __init__(
        self,
        context: MongoDbContext,
        entity_type: type[TEntity],
        *,
        id_field: str = "id",
        collection_name: str | None = None,
    ) -> None:
        self._context = context
        self._codec: EntityCodec[TEntity] = EntityCodec(entity_type, id_field=id_field)
        self._collection_name = collection_name or collection_name_for(entity_type)

    @property
    def collection_name(self) -> str:
        return self._collection_name

    @property
    def _collection(self) -> AsyncCollection[dict[str, Any]]:
        return self._context.get_collection(self._collection_name)

    @property
    def _session(self) -> AsyncClientSession | None:
        return self._context.session

    async def find_by_id(self, entity_id: TId) -> TEntity | None:
        document = await self._collection.find_one(
            {ID_ELEMENT: self._codec.to_bson_id(entity_id)}, session=self._session
        )
        return None if document is None else self._codec.from_document(document)

    async def find_one(self, specification: Specification[TEntity]) -> TEntity | None:
        """Returns the first entity matching the specification, or None."""
        found = await self._query(specification.window(skip=specification.skip, take=1))
        return found[0] if found else None

    async def find(self, specification: Specification[TEntity]) -> Sequence[TEntity]:
        return await self._query(specification)

    async def get_all(self) -> Sequence[TEntity]:
        return await self._query(Specification())

    async def exists(self, specification: Specification[TEntity] | None = None) -> bool:
        criteria = specification.criteria if specification else None
        count = await self._collection.count_documents(
            build_filter(self._codec, criteria), limit=1, session=self._session
        )
        return count > 0

    async def count(self, specification: Specification[TEntity] | None = None) -> int:
        criteria = specification.criteria if specification else None
        return await self._count(build_filter(self._codec, criteria))

    async def get_by_page_filter(
        self,
        request: PageRequest,
        specification: Specification[TEntity] | None = None,
    ) -> PageList[TEntity]:
        """Returns one page, combining the specification with the request's filters and sorts.

        The specification's own window is ignored in favour of the request's page. Documents
        are always ordered by ``_id`` last, so pages never overlap.

        Raises:
            BadRequestException: When a filter or sort names an unknown field or bad value.
        """
        criteria = specification.criteria if specification else None
        requested = parse_filters(request.filters, allowed_fields=self._codec.field_names)
        if requested is not None:
            criteria = requested if criteria is None else criteria & requested
        query = build_filter(self._codec, criteria)

        sorts = parse_sorts(request.sorts, allowed_fields=self._codec.field_names)
        if not sorts and specification is not None:
            sorts = specification.sorts

        total = await self._count(query)
        cursor = self._collection.find(
            query,
            sort=build_sort(self._codec, sorts),
            skip=request.offset,
            limit=request.page_size,
            session=self._session,
        )
        items = [self._codec.from_document(document) for document in await cursor.to_list()]
        return PageList(
            items=tuple(items), total_items=total, page=request.page, page_size=request.page_size
        )

    async def add(self, entity: TEntity) -> TEntity:
        self._context.track(entity)

        async def insert(session: AsyncClientSession | None) -> None:
            await self._collection.insert_one(self._codec.to_document(entity), session=session)

        self._context.add_command(insert)
        return entity

    async def add_range(self, entities: Iterable[TEntity]) -> None:
        for entity in entities:
            await self.add(entity)

    async def update(self, entity: TEntity) -> TEntity:
        """Queues a full replacement of the stored document.

        Raises (when the commands run):
            NotFoundException: When no document with the entity's id exists.
        """
        self._context.track(entity)

        async def replace(session: AsyncClientSession | None) -> None:
            result = await self._collection.replace_one(
                {ID_ELEMENT: self._codec.id_of(entity)},
                self._codec.to_document(entity),
                session=session,
            )
            if result.matched_count == 0:
                message = f"Item with ID '{getattr(entity, self._codec.id_field)}' not found"
                raise NotFoundException(message)

        self._context.add_command(replace)
        return entity

    async def delete(self, entity: TEntity) -> None:
        self._context.track(entity)
        self._queue_delete([self._codec.id_of(entity)])

    async def delete_range(self, entities: Iterable[TEntity]) -> None:
        entity_list = list(entities)
        for entity in entity_list:
            self._context.track(entity)
        self._queue_delete([self._codec.id_of(entity) for entity in entity_list])

    async def delete_by_id(self, entity_id: TId) -> None:
        entity = await self.find_by_id(entity_id)
        if entity is None:
            message = f"Item with ID '{entity_id}' not found"
            raise NotFoundException(message)
        await self.delete(entity)

    def _queue_delete(self, ids: list[object]) -> None:
        if not ids:
            return

        async def remove(session: AsyncClientSession | None) -> None:
            await self._collection.delete_many({ID_ELEMENT: {"$in": ids}}, session=session)

        self._context.add_command(remove)

    async def _count(self, query: dict[str, Any]) -> int:
        return await self._collection.count_documents(query, session=self._session)

    async def _query(self, specification: Specification[TEntity]) -> list[TEntity]:
        sorts: tuple[Sort, ...] = specification.sorts
        cursor = self._collection.find(
            build_filter(self._codec, specification.criteria),
            sort=build_sort(self._codec, sorts),
            skip=specification.skip or 0,
            limit=specification.take or 0,
            session=self._session,
        )
        return [self._codec.from_document(document) for document in await cursor.to_list()]
