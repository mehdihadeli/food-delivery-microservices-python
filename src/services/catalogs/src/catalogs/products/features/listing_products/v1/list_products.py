"""Query and handler for listing products one page at a time."""

from dataclasses import dataclass

from mediatr import Mediator
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.products.models.product import Product
from catalogs.shared.exceptions import InvalidValueException
from platform_abstractions.paging import PageList, PageRequest
from platform_abstractions.queries import Query
from platform_core.exceptions import BadRequestException
from platform_core.page_filters import parse_filters, parse_sorts
from platform_persistence_postgres import SqlAlchemyRepository

FILTERABLE_FIELDS = frozenset({"id", "name", "category_id", "price"})
SORTABLE_FIELDS = frozenset({"id", "name", "category_id"})
MIN_PAGE_NUMBER = 1
MIN_PAGE_SIZE = 1
DEFAULT_LIST_PAGE_SIZE = 10
MAX_LIST_PAGE_SIZE = 100
# Newest first by default; the repository appends id ascending as the final tie-breaker.
DEFAULT_SORT = "-created"


@dataclass(frozen=True, slots=True, kw_only=True)
class ListProducts(Query[PageList[Product]]):
    """Requests one page of products with optional filters and sorts."""

    page_number: int = MIN_PAGE_NUMBER
    page_size: int = DEFAULT_LIST_PAGE_SIZE
    filters: str | None = None
    sort_order: str | None = None

    def __post_init__(self) -> None:
        if self.page_number < MIN_PAGE_NUMBER:
            message = f"pageNumber must be at least {MIN_PAGE_NUMBER}."
            raise InvalidValueException(message)
        if not MIN_PAGE_SIZE <= self.page_size <= MAX_LIST_PAGE_SIZE:
            message = f"pageSize must be between {MIN_PAGE_SIZE} and {MAX_LIST_PAGE_SIZE}."
            raise InvalidValueException(message)
        try:
            parse_filters(self.filters, allowed_fields=FILTERABLE_FIELDS)
            parse_sorts(self.sort_order, allowed_fields=SORTABLE_FIELDS)
        except BadRequestException as error:
            raise InvalidValueException(error.message) from error


@Mediator.handler
class ListProductsHandler:
    """Reads a page of products through the platform repository."""

    def __init__(self, session: AsyncSession) -> None:
        self._repository = SqlAlchemyRepository(session, Product)

    async def handle(self, request: ListProducts) -> PageList[Product]:
        page_request = PageRequest(
            page=request.page_number,
            page_size=request.page_size,
            filters=request.filters,
            sorts=request.sort_order or DEFAULT_SORT,
        )
        return await self._repository.get_by_page_filter(page_request)
