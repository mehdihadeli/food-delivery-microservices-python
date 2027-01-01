# SQLAlchemy in This Repo

The repo uses SQLAlchemy 2.0 in async mode. PostgreSQL is reached through the `postgresql+asyncpg` driver. Generic persistence pieces live in the `platform-persistence-postgres` package (`src/platform/persistence-postgres`). Catalogs-specific wiring lives in `src/services/catalogs/src/catalogs/shared/data/`, and its models live in `src/services/catalogs/src/catalogs/products/models/`.

## Layers

| Layer | File | Role |
| --- | --- | --- |
| Naming convention and declarative base | [base.py](../src/platform/persistence-postgres/src/platform_persistence_postgres/base.py) | `NAMING_CONVENTION` and the shared `Base`. |
| Engine and session factory | [engine.py](../src/platform/persistence-postgres/src/platform_persistence_postgres/engine.py) | Creates the async engine and session factory. |
| Connection and pool settings | [options.py](../src/platform/persistence-postgres/src/platform_persistence_postgres/options.py) | `PostgresOptions` reads `POSTGRES_*` variables. |
| Transactions for commands | [transaction_behavior.py](../src/platform/persistence-postgres/src/platform_persistence_postgres/transaction_behavior.py) | Runs `TxRequest` commands in one transaction. |
| Catalogs metadata registry | [catalog_db_context.py](../src/services/catalogs/src/catalogs/shared/data/catalog_db_context.py) | `MAPPED_CLASSES` and the messaging tables, registered on shared metadata. |
| Migrations | [migrations/env.py](../src/services/catalogs/src/catalogs/shared/data/migrations/env.py) and [versions/0001_initial.py](../src/services/catalogs/src/catalogs/shared/data/migrations/versions/0001_initial.py) | Alembic environment and the initial revision. |
| Models | [product.py](../src/services/catalogs/src/catalogs/products/models/product.py) | `Product` and related aggregate models. |
| Settings | [settings.py](../src/services/catalogs/src/catalogs/settings.py) | `CATALOGS_*` settings, and `postgres_options()` to build `PostgresOptions`. |

## Naming convention

`Base` sets a `MetaData` naming convention so constraint names are stable across databases:

| Key | Template |
| --- | --- |
| `ix` | `ix_%(column_0_label)s` |
| `uq` | `uq_%(table_name)s_%(column_0_name)s` |
| `ck` | `ck_%(table_name)s_%(constraint_name)s` |
| `fk` | `fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s` |
| `pk` | `pk_%(table_name)s` |

Subclass the shared `Base`. Do not name constraints by hand unless you have a reason; the template keeps migration diffs predictable.

## Models

Models use typed `Mapped[...]` columns. A minimal example of the pattern:

```python
class Example(Base):
    __tablename__ = "examples"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
```

Notes:

- `Mapped[str | None]` makes the column nullable. `Mapped[str]` makes it `NOT NULL`.
- `Uuid` is SQLAlchemy's portable UUID type.
- Use `Numeric` and `Decimal` for money, never `float`. Check `product.py` for the exact types used by catalogs.
- Register every new mapped class in `MAPPED_CLASSES` in `catalog_db_context.py`, so migrations see it.

## Engine and sessions

`create_engine` in `engine.py` builds the async engine with `pool_pre_ping=True` and the pool settings from `PostgresOptions`. The session factory is created with `expire_on_commit=False`:

```python
async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
```

`expire_on_commit=False` is deliberate. Objects stay readable after `commit()`. With the default setting, attributes expire and reading them in async code triggers a lazy load, which raises an error. Keep this setting, or refresh objects explicitly.

## Transactions

Commands that implement `TxRequest` run inside one transaction. The mediator behavior in `transaction_behavior.py` wraps the handler, so handlers do not commit themselves. Queries do not use this behavior.

```python
class CreateProduct(Command[int], TxRequest): ...
```

A write is not persisted until the transaction commits. If the handler raises, the transaction rolls back.

## Reads

Use `select()` with `scalar`, `scalars`, or `execute`. Always add `order_by` before `offset` and `limit`, so pages are stable:

```python
statement = (
    select(Product)
    .order_by(Product.name, Product.id)
    .offset((page - 1) * page_size)
    .limit(page_size)
)
products = await session.scalars(statement)
```

## Schema changes

The schema is owned by Alembic migrations. Apply revisions with the commands in the next section. Startup runs migrations only when `CATALOGS_MIGRATE_ON_STARTUP` is enabled, and `create_all` does not alter existing tables, so it must not replace the migration step.

## Migrations

The catalogs service owns its Alembic revisions in `src/services/catalogs/src/catalogs/shared/data/migrations/`. `env.py` uses `messaging_schema().metadata`, which covers every Catalogs table and the outbox, dead-letter, and inbox tables. The initial revision is `versions/0001_initial.py`.

Run the commands from the workspace root:

```bash
just db-upgrade   # catalogs migrate: upgrade to the latest revision
just db-check     # catalogs migrate --check: exit 1 if not at the latest revision
```

Without just, run `uv run --package catalogs catalogs migrate` or `uv run --package catalogs catalogs migrate --check`.

Review any new revision before applying it, especially data changes and SQLite/PostgreSQL differences. Add every new mapped class to `MAPPED_CLASSES` in `catalog_db_context.py`, so autogeneration sees it.

## Configuration

Connection and pool settings come from `POSTGRES_*` variables through `PostgresOptions`. Nested values use `__`:

```bash
POSTGRES_CONNECTION_STRING=postgresql://user:password@127.0.0.1:5432/catalogs
POSTGRES_POOL_SIZE=10
```

A plain `postgresql://` or `postgres://` URL is upgraded to `postgresql+asyncpg://`. The connection string is a secret; keep it in the ignored `.env` file or the environment, never in source control.

`CATALOGS_MIGRATE_ON_STARTUP` controls whether the API runs migrations at startup. It is off by default; use `just db-upgrade` for local development.

## Testing

Integration tests run against PostgreSQL in a Testcontainers container. Set `TESTING_REQUIRE_DOCKER=true` to fail instead of skipping when Docker is unavailable. Follow the fixtures in the catalogs `tests/conftest.py` files rather than creating a database by hand.

## Checklist for model changes

1. Edit the model with `Mapped[...]` types, and register new classes in `MAPPED_CLASSES`.
2. Add a test that writes and reads the new column through the API.
3. Generate and review an Alembic revision, then apply it with `just db-upgrade`.
4. Run `just db-check` and `just check`.

See also [10_adding_a_feature_slice.md](10_adding_a_feature_slice.md) and [15_just_tasks.md](15_just_tasks.md).
