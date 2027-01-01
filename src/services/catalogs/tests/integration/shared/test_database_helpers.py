import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from catalogs.brands.models import Brand
from catalogs_testkit.fakers import BrandFaker
from platform_testing.shared_fixture import SharedFixture

SEEDED_BRAND_ID = 1
EXTRA_BRAND_ID = 2


def _extra_brand() -> Brand:
    # The seeder already owns id 1.
    return BrandFaker(seed=2).generate_many(EXTRA_BRAND_ID)[-1]


async def should_find_inserted_entity_when_it_was_committed(
    integration_test: SharedFixture,
) -> None:
    brand = _extra_brand()

    await integration_test.insert_db(brand)

    found = await integration_test.find_db(Brand, EXTRA_BRAND_ID)
    assert found is not None
    assert found.name == brand.name


async def should_find_seeded_entity_when_test_starts(integration_test: SharedFixture) -> None:
    assert await integration_test.find_db(Brand, SEEDED_BRAND_ID) is not None


async def should_return_none_when_entity_does_not_exist(integration_test: SharedFixture) -> None:
    assert await integration_test.find_db(Brand, 999_999) is None


async def should_leave_no_row_when_action_runs_in_a_rolled_back_transaction(
    integration_test: SharedFixture,
) -> None:
    async def insert(session: AsyncSession) -> None:
        session.add(_extra_brand())
        await session.flush()

    await integration_test.execute_db_and_roll_back(insert)

    assert await integration_test.find_db(Brand, EXTRA_BRAND_ID) is None


async def should_leave_no_row_when_committed_action_raises(
    integration_test: SharedFixture,
) -> None:
    async def insert_then_fail(session: AsyncSession) -> None:
        session.add(_extra_brand())
        await session.flush()
        message = "boom"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="boom"):
        await integration_test.execute_db(insert_then_fail)

    assert await integration_test.find_db(Brand, EXTRA_BRAND_ID) is None


async def should_insert_same_key_when_first_test_wrote_it(integration_test: SharedFixture) -> None:
    await integration_test.insert_db(_extra_brand())


async def should_insert_same_key_when_second_test_writes_it(
    integration_test: SharedFixture,
) -> None:
    # A primary-key violation here means the previous test's row survived the reset.
    await integration_test.insert_db(_extra_brand())
