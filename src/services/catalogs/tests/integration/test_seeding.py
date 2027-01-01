import asyncio

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine
from typer.testing import CliRunner

from catalogs.cli import app
from catalogs.products.models import Product
from platform_testing.containers import PostgresFixture


async def _count_products(connection_string: str) -> int:
    engine = create_async_engine(connection_string)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(select(func.count()).select_from(Product))
            return int(result.scalar_one())
    finally:
        await engine.dispose()


def should_insert_rows_once_and_skip_them_on_repeat_when_seeding_twice(
    postgres_container: PostgresFixture,
) -> None:
    runner = CliRunner()
    environment = {**postgres_container.environment(), "APP_ENVIRONMENT": "Test"}

    assert runner.invoke(app, ["migrate"], env=environment).exit_code == 0

    first = runner.invoke(app, ["seed"], env=environment)
    assert first.exit_code == 0, first.output
    products_after_first = asyncio.run(_count_products(postgres_container.connection_string))
    assert products_after_first > 0

    second = runner.invoke(app, ["seed"], env=environment)
    assert second.exit_code == 0, second.output
    assert (
        asyncio.run(_count_products(postgres_container.connection_string)) == products_after_first
    )


def should_refuse_without_writing_when_environment_is_production_against_real_database(
    postgres_container: PostgresFixture,
) -> None:
    runner = CliRunner()
    environment = {**postgres_container.environment(), "APP_ENVIRONMENT": "Production"}

    assert runner.invoke(app, ["migrate"], env=environment).exit_code == 0
    before = asyncio.run(_count_products(postgres_container.connection_string))

    result = runner.invoke(app, ["seed"], env=environment)

    assert result.exit_code == 1
    assert asyncio.run(_count_products(postgres_container.connection_string)) == before
