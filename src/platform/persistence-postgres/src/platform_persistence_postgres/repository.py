"""SQLAlchemy implementation of the platform `Repository` contract."""

from collections.abc import Iterable, Sequence
from typing import Any, cast

from sqlalchemy import ScalarResult, Select, exists, func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from platform_abstractions.paging import PageList, PageRequest
from platform_abstractions.specification import Sort, Specification
from platform_core.exceptions import NotFoundException
from platform_core.page_filters import parse_filters, parse_sorts
from platform_persistence_postgres.interceptors import INCLUDE_DELETED_OPTION
from platform_persistence_postgres.query import (
    apply_specification,
    build_clause,
    column_names,
    order_clauses,
)


class SqlAlchemyRepository[TEntity, TId]:
    """Repository over one mapped class, working inside the given session.

    Changes are tracked by the session and written when the unit of work commits, so `add`,
    `update` and `delete` do not touch the database by themselves.

    Args:
        session: The request-scoped session.
        entity_type: The mapped class.
        id_attribute: Name of the identity column.
        include_deleted: When True, soft-deleted rows are returned as well.
    """

    def __init__(
        self,
        session: AsyncSession,
        entity_type: type[TEntity],
        *,
        id_attribute: str = "id",
        include_deleted: bool = False,
    ) -> None:
        self._session = session
        self._entity_type = entity_type
        self._id_attribute = id_attribute
        self._options: dict[str, bool] = {INCLUDE_DELETED_OPTION: True} if include_deleted else {}
        self._columns = column_names(entity_type)

    @property
    def _id(self) -> InstrumentedAttribute[Any]:
        return getattr(self._entity_type, self._id_attribute)

    def _select(self) -> Select[Any]:
        return select(self._entity_type)

    async def find_by_id(self, entity_id: TId) -> TEntity | None:
        result = await self._scalars(self._select().where(self._id == entity_id))
        return result.one_or_none()

    async def find_one(self, specification: Specification[TEntity]) -> TEntity | None:
        """Returns the first entity matching the specification, or None."""
        statement = apply_specification(self._select(), self._entity_type, specification).limit(1)
        return (await self._scalars(statement)).first()

    async def find(self, specification: Specification[TEntity]) -> Sequence[TEntity]:
        statement = apply_specification(self._select(), self._entity_type, specification)
        return (await self._scalars(statement)).all()

    async def get_all(self) -> Sequence[TEntity]:
        return (await self._scalars(self._select().order_by(self._id))).all()

    async def exists(self, specification: Specification[TEntity] | None = None) -> bool:
        inner = apply_specification(
            self._select(), self._entity_type, specification, with_window=False
        ).order_by(None)
        result = await self._session.scalar(
            select(exists(inner.with_only_columns(self._id))), execution_options=self._options
        )
        return bool(result)

    async def count(self, specification: Specification[TEntity] | None = None) -> int:
        inner = apply_specification(
            self._select(), self._entity_type, specification, with_window=False
        ).order_by(None)
        return await self._count(inner)

    async def get_by_page_filter(
        self,
        request: PageRequest,
        specification: Specification[TEntity] | None = None,
    ) -> PageList[TEntity]:
        """Returns one page, combining the specification with the request's filters and sorts.

        The specification's own window is ignored in favour of the request's page. Rows are
        always ordered by the identity column last, so pages never overlap.

        Raises:
            BadRequestException: When a filter or sort names an unknown field or bad value.
        """
        statement = self._select()
        criteria = specification.criteria if specification else None
        requested = parse_filters(request.filters, allowed_fields=self._columns)
        if requested is not None:
            criteria = requested if criteria is None else criteria & requested
        if criteria is not None:
            statement = statement.where(build_clause(self._entity_type, criteria))

        total = await self._count(statement.order_by(None))

        sorts = parse_sorts(request.sorts, allowed_fields=self._columns)
        if not sorts and specification is not None:
            sorts = specification.sorts
        if all(sort.field != self._id_attribute for sort in sorts):
            sorts = (*sorts, Sort(field=self._id_attribute))
        statement = statement.order_by(*order_clauses(self._entity_type, sorts))
        statement = statement.offset(request.offset).limit(request.page_size)

        items = (await self._scalars(statement)).all()
        return PageList(
            items=tuple(items), total_items=total, page=request.page, page_size=request.page_size
        )

    async def add(self, entity: TEntity) -> TEntity:
        self._session.add(entity)
        return entity

    async def add_range(self, entities: Iterable[TEntity]) -> None:
        self._session.add_all(entities)

    async def update(self, entity: TEntity) -> TEntity:
        """Marks the entity for update; detached instances are merged into the session."""
        if inspect(entity).detached:
            return await self._session.merge(entity)
        self._session.add(entity)
        return entity

    async def delete(self, entity: TEntity) -> None:
        await self._session.delete(entity)

    async def delete_range(self, entities: Iterable[TEntity]) -> None:
        for entity in entities:
            await self._session.delete(entity)

    async def delete_by_id(self, entity_id: TId) -> None:
        entity = await self.find_by_id(entity_id)
        if entity is None:
            message = f"Item with ID '{entity_id}' not found"
            raise NotFoundException(message)
        await self._session.delete(entity)

    async def _scalars(self, statement: Select[Any]) -> ScalarResult[TEntity]:
        result = await self._session.scalars(statement, execution_options=self._options)
        return cast("ScalarResult[TEntity]", result)

    async def _count(self, statement: Select[Any]) -> int:
        counted = select(func.count()).select_from(statement.subquery())
        return int(await self._session.scalar(counted, execution_options=self._options) or 0)
