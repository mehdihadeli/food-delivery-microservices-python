"""Query and handler for the denormalised product view with paging."""

from dataclasses import dataclass

from mediatr import Mediator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.models.product_view import ProductView
from catalogs.shared.exceptions import InvalidValueException
from platform_abstractions.paging import PageList
from platform_abstractions.queries import Query

MIN_PAGE = 1
MIN_PAGE_SIZE = 1
MAX_PAGE_SIZE = 100


@dataclass(frozen=True, slots=True, kw_only=True)
class GetProductsView(Query[PageList[ProductView]]):
    """Requests one page of product view rows ordered by name then id."""

    page: int
    page_size: int

    def __post_init__(self) -> None:
        if self.page < MIN_PAGE:
            message = f"page must be at least {MIN_PAGE}."
            raise InvalidValueException(message)
        if not MIN_PAGE_SIZE <= self.page_size <= MAX_PAGE_SIZE:
            message = f"pageSize must be between {MIN_PAGE_SIZE} and {MAX_PAGE_SIZE}."
            raise InvalidValueException(message)


@Mediator.handler
class GetProductsViewHandler:
    """Reads product view rows directly; names are denormalised at write time."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def handle(self, request: GetProductsView) -> PageList[ProductView]:
        total_items = await self._session.scalar(select(func.count()).select_from(ProductView))
        statement = (
            select(ProductView)
            .order_by(ProductView.product_name, ProductView.product_id)
            .offset((request.page - 1) * request.page_size)
            .limit(request.page_size)
        )
        items = list((await self._session.scalars(statement)).all())
        return PageList(
            items=items,
            total_items=total_items or 0,
            page=request.page,
            page_size=request.page_size,
        )
