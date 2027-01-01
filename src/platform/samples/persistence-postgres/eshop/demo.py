"""Translate specifications offline or query a temporary PostgreSQL table."""

import asyncio

from sqlalchemy import Integer, String, select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from platform_abstractions.specification import Field
from platform_persistence_postgres import build_clause
from platform_persistence_postgres.engine import create_engine
from platform_persistence_postgres.options import PostgresOptions


class Base(DeclarativeBase):
    """Sample-only base so the demo needs no application metadata."""


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    rating: Mapped[int] = mapped_column(Integer)


async def _run_live(options: PostgresOptions) -> None:
    engine = create_engine(options)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "CREATE TEMPORARY TABLE restaurants "
                    "(id integer, name varchar(100), rating integer) ON COMMIT DROP"
                )
            )
            await connection.execute(
                text("INSERT INTO restaurants VALUES (1, 'Pizza House', 5), (2, 'Sushi House', 3)")
            )
            criteria = Field("rating").ge(4) & Field("name").starts_with("Piz")
            result = await connection.execute(
                select(Restaurant.name).where(build_clause(Restaurant, criteria))
            )
            names = list(result.scalars())
            if names != ["Pizza House"]:
                message = f"Unexpected PostgreSQL query result: {names!r}"
                raise RuntimeError(message)
            print(f"postgres: matching restaurants: {names}")  # noqa: T201
    finally:
        await engine.dispose()


def run_live() -> None:
    asyncio.run(_run_live(PostgresOptions()))


def run_demo() -> None:
    criteria = Field("rating").ge(4) & Field("name").starts_with("Piz")
    clause = build_clause(Restaurant, criteria)
    sql = clause.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    print(f"where clause: {sql}")  # noqa: T201
