import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from platform_persistence_postgres.base import Base, ColumnLength, snake_case
from platform_persistence_postgres.connection import ConnectionFactory
from platform_persistence_postgres.engine import create_engine
from platform_persistence_postgres.options import PostgresOptions


def should_upgrade_to_asyncpg_when_url_is_plain_postgresql() -> None:
    options = PostgresOptions(connection_string="postgresql://u:p%40ss@host:5432/db")

    assert options.async_url == "postgresql+asyncpg://u:p%40ss@host:5432/db"


def should_upgrade_to_asyncpg_when_url_uses_postgres_alias() -> None:
    options = PostgresOptions(connection_string="postgres://u:p@host/db")

    assert options.async_url.startswith("postgresql+asyncpg://")


@pytest.mark.parametrize(
    "url",
    ["postgresql+asyncpg://u:p@host/db", "sqlite+aiosqlite:///test.db"],
)
def should_keep_url_when_driver_is_already_specified(url: str) -> None:
    assert PostgresOptions(connection_string=url).async_url == url


def should_raise_when_connection_string_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POSTGRES_CONNECTION_STRING", raising=False)

    with pytest.raises(ValueError, match="POSTGRES_CONNECTION_STRING"):
        _ = PostgresOptions().async_url


def should_read_settings_from_environment_when_variables_are_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_CONNECTION_STRING", "postgresql://u:p@host/db")
    monkeypatch.setenv("POSTGRES_POOL_SIZE", "3")

    options = PostgresOptions()

    assert options.pool_size == 3
    assert options.async_url.endswith("@host/db")


def should_not_reveal_password_when_options_are_printed() -> None:
    options = PostgresOptions(connection_string="postgresql://u:secret@host/db")

    assert "secret" not in repr(options)


def should_create_engine_without_pool_arguments_when_dialect_is_sqlite() -> None:
    options = PostgresOptions(connection_string="sqlite+aiosqlite://")

    assert create_engine(options).dialect.name == "sqlite"


def should_create_engine_with_pool_arguments_when_dialect_is_postgresql() -> None:
    options = PostgresOptions(
        connection_string="postgresql://u:p@localhost/db", pool_size=2, max_overflow=1
    )

    engine = create_engine(options)

    assert "Pool size: 2" in engine.pool.status()


@pytest.mark.parametrize(
    ("name", "expected"),
    [("OrderItem", "order_item"), ("Product", "product"), ("HTTPRequest", "http_request")],
)
def should_convert_class_name_to_snake_case(name: str, expected: str) -> None:
    assert snake_case(name) == expected


def should_name_constraints_deterministically_when_metadata_is_created() -> None:
    assert Base.metadata.naming_convention["pk"] == "pk_%(table_name)s"
    assert ColumnLength.NORMAL == 50


async def should_return_rows_when_querying_through_connection_factory() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with ConnectionFactory(engine) as factory:
        rows = await factory.query_all(text("select 1 as one, 2 as two"))
        first = await factory.query_one(text("select :value"), {"value": 5})
        missing = await factory.query_one(text("select 1 where 1 = 2"))

    assert len(rows) == 1
    assert first is not None
    assert list(first.values()) == [5]
    assert missing is None
    await engine.dispose()


async def should_reuse_connection_until_it_is_closed_when_requesting_repeatedly() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    factory = ConnectionFactory(engine)

    first = await factory.get_or_create_connection()
    second = await factory.get_or_create_connection()
    await factory.close()
    third = await factory.get_or_create_connection()

    assert first is second
    assert third is not first
    await factory.close()
    await engine.dispose()
