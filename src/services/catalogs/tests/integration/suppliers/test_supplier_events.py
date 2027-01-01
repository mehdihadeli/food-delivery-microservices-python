from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.suppliers.features.supplier_created.v1.supplier_created_handler import (
    SupplierCreatedHandler,
)
from catalogs.suppliers.features.supplier_deleted.v1.supplier_deleted_handler import (
    SupplierDeletedHandler,
)
from catalogs.suppliers.features.supplier_updated.v1.supplier_updated_handler import (
    SupplierUpdatedHandler,
)
from catalogs.suppliers.models import Supplier
from food_delivery_contracts.catalogs.events import (
    SupplierCreatedV1,
    SupplierDeletedV1,
    SupplierUpdatedV1,
)
from platform_persistence_postgres.interceptors import INCLUDE_DELETED_OPTION
from platform_testing.shared_fixture import SharedFixture

NEW_SUPPLIER_ID = 900_001


async def _read_supplier(session: AsyncSession, supplier_id: int) -> Supplier | None:
    return await session.get(
        Supplier, supplier_id, execution_options={INCLUDE_DELETED_OPTION: True}
    )


async def _find_supplier(integration_test: SharedFixture) -> Supplier | None:
    return await integration_test.execute_db(
        lambda session: _read_supplier(session, NEW_SUPPLIER_ID)
    )


async def should_insert_supplier_when_supplier_created_is_consumed(
    integration_test: SharedFixture,
) -> None:
    event = SupplierCreatedV1(id=NEW_SUPPLIER_ID, name="Acme")

    await integration_test.execute_db(lambda session: SupplierCreatedHandler(session).handle(event))

    found = await _find_supplier(integration_test)
    assert found is not None
    assert found.name == "Acme"


async def should_keep_one_row_when_same_supplier_created_is_delivered_twice(
    integration_test: SharedFixture,
) -> None:
    event = SupplierCreatedV1(id=NEW_SUPPLIER_ID, name="Acme")

    for _ in range(2):
        await integration_test.execute_db(
            lambda session: SupplierCreatedHandler(session).handle(event)
        )

    async def count(session: AsyncSession) -> int:
        result = await session.execute(select(Supplier).where(Supplier.id == NEW_SUPPLIER_ID))
        return len(result.scalars().all())

    assert await integration_test.execute_db(count) == 1


async def should_rename_supplier_when_supplier_updated_is_consumed(
    integration_test: SharedFixture,
) -> None:
    await integration_test.execute_db(
        lambda session: SupplierCreatedHandler(session).handle(
            SupplierCreatedV1(id=NEW_SUPPLIER_ID, name="Acme")
        )
    )

    await integration_test.execute_db(
        lambda session: SupplierUpdatedHandler(session).handle(
            SupplierUpdatedV1(id=NEW_SUPPLIER_ID, name="Acme Renamed")
        )
    )

    found = await _find_supplier(integration_test)
    assert found is not None
    assert found.name == "Acme Renamed"


async def should_flag_supplier_removed_without_deleting_row_when_supplier_deleted_is_consumed(
    integration_test: SharedFixture,
) -> None:
    await integration_test.execute_db(
        lambda session: SupplierCreatedHandler(session).handle(
            SupplierCreatedV1(id=NEW_SUPPLIER_ID, name="Acme")
        )
    )

    await integration_test.execute_db(
        lambda session: SupplierDeletedHandler(session).handle(
            SupplierDeletedV1(id=NEW_SUPPLIER_ID)
        )
    )

    found = await _find_supplier(integration_test)
    assert found is not None
    assert found.is_deleted is True
