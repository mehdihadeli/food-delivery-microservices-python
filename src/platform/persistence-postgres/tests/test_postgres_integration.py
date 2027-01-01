"""Runs against a real PostgreSQL started with Docker (testcontainers); skipped without Docker."""

from typing import cast

import pytest
from persistence_base import PersistenceTestBase
from sqlalchemy import Integer, MetaData, String, Table
from sqlalchemy.orm import Mapped, mapped_column

from platform_abstractions.paging import PageRequest
from platform_core.domain_events import AggregatesDomainEventsStorage
from platform_persistence_postgres.base import AuditMixin, SoftDeleteMixin
from platform_persistence_postgres.engine import create_engine, create_session_factory
from platform_persistence_postgres.interceptors import DOMAIN_EVENTS_STORAGE_KEY
from platform_persistence_postgres.migrations import DatabaseMigrator
from platform_persistence_postgres.options import PostgresOptions
from platform_persistence_postgres.repository import SqlAlchemyRepository
from platform_persistence_postgres.unit_of_work import SqlAlchemyUnitOfWork

pytestmark = pytest.mark.integration


class Gadget(AuditMixin, SoftDeleteMixin, PersistenceTestBase):
    __tablename__ = "gadget"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(50))


async def should_page_and_soft_delete_when_running_on_postgresql(postgres_url: str) -> None:
    engine = create_engine(PostgresOptions(connection_string=postgres_url))
    # Other packages (for example Catalogs' `catalog` schema) add tables to the shared
    # `Base.metadata` in the same process. Create only this test's table in a fresh database.
    gadget_metadata = MetaData()
    cast("Table", Gadget.__table__).to_metadata(gadget_metadata)
    await DatabaseMigrator(engine, metadata=gadget_metadata).run()
    factory = create_session_factory(engine)
    storage = AggregatesDomainEventsStorage()

    async with factory(info={DOMAIN_EVENTS_STORAGE_KEY: storage}) as session:
        repository = SqlAlchemyRepository(session, Gadget)
        await repository.add_range([Gadget(id=i, name=f"gadget {i}") for i in range(1, 6)])
        await SqlAlchemyUnitOfWork(session, storage).commit()

        page = await repository.get_by_page_filter(
            PageRequest(page=1, page_size=2, filters="name@=gadget", sorts="-id")
        )
        await repository.delete_by_id(5)
        await SqlAlchemyUnitOfWork(session, storage).commit()

        assert [item.id for item in page.items] == [5, 4]
        assert page.total_items == 5
        assert await repository.count() == 4
        assert await SqlAlchemyRepository(session, Gadget, include_deleted=True).count() == 5

    await engine.dispose()
