"""Runs against a real standalone MongoDB started with Docker; skipped without it."""

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from decimal import Decimal
from logging import getLogger
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from testcontainers.community.mongodb import MongoDbContainer
from testcontainers.core.container import DockerContainer

from platform_abstractions.events import DomainEventPublisher
from platform_abstractions.paging import PageRequest
from platform_core.domain_events import AggregatesDomainEventsStorage
from platform_persistence_mongo.client import create_client, get_database
from platform_persistence_mongo.context import MongoDbContext, TransactionSupport
from platform_persistence_mongo.options import MongoOptions
from platform_persistence_mongo.repository import MongoRepository
from platform_persistence_mongo.unit_of_work import MongoUnitOfWork

pytestmark = pytest.mark.integration

logger = getLogger(__name__)


@dataclass
class Gadget:
    id: UUID
    display_name: str
    price: Decimal
    stock: int


def _remove_container(container: DockerContainer) -> None:
    """Force-stops the container and deletes its volumes. Runs on startup failure and teardown."""
    try:
        container.stop(force=True, delete_volume=True)
    except Exception as error:  # noqa: BLE001 - removal is best effort; Ryuk is the backstop
        logger.warning("Could not remove MongoDB test container: %s", error)


@pytest.fixture(scope="session")
def mongo_url() -> Iterator[str]:
    """One MongoDB container per test run; skips the test when Docker is unavailable."""
    container = MongoDbContainer("mongo:8")
    try:
        container.start()
    except Exception as error:  # noqa: BLE001 - any startup failure means no usable Docker
        _remove_container(container)
        pytest.skip(f"Docker is not available: {error}")
    try:
        yield container.get_connection_url()
    finally:
        _remove_container(container)


@pytest.fixture
async def real_context(mongo_url: str) -> AsyncIterator[MongoDbContext]:
    options = MongoOptions(connection_string=mongo_url, database_name=f"test_{uuid4().hex}")
    client = create_client(options)
    database = get_database(client, options)
    yield MongoDbContext(client, database, TransactionSupport())
    await client.drop_database(database.name)
    await client.close()


async def should_page_filter_and_round_trip_when_running_on_mongodb(
    real_context: MongoDbContext,
) -> None:
    repository = MongoRepository(real_context, Gadget)
    unit_of_work = MongoUnitOfWork(
        real_context, AggregatesDomainEventsStorage(), AsyncMock(spec=DomainEventPublisher)
    )
    gadgets = [
        Gadget(id=uuid4(), display_name=f"gadget {i}", price=Decimal(i) / 4, stock=i)
        for i in range(1, 6)
    ]
    await repository.add_range(gadgets)
    await unit_of_work.commit()

    page = await repository.get_by_page_filter(
        PageRequest(page=1, page_size=2, filters="display_name@=gadget,stock>=2", sorts="-stock")
    )

    assert [item.stock for item in page.items] == [5, 4]
    assert page.total_items == 4
    assert await repository.find_by_id(gadgets[0].id) == gadgets[0]


async def should_persist_through_the_unit_of_work_when_the_server_is_standalone(
    real_context: MongoDbContext,
) -> None:
    repository = MongoRepository(real_context, Gadget)
    unit_of_work = MongoUnitOfWork(
        real_context, AggregatesDomainEventsStorage(), AsyncMock(spec=DomainEventPublisher)
    )
    gadget = Gadget(id=uuid4(), display_name="solo", price=Decimal("1.5"), stock=3)

    async def action() -> None:
        await repository.add(gadget)

    await unit_of_work.execute_transactional(action)

    assert await repository.find_by_id(gadget.id) == gadget
