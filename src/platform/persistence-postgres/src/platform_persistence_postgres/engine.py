"""Engine and session factory creation."""

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session

from platform_persistence_postgres.interceptors import InterceptorOptions, install_interceptors
from platform_persistence_postgres.options import PostgresOptions


def create_engine(options: PostgresOptions) -> AsyncEngine:
    """Creates the async engine with a health-checked connection pool.

    Pool sizing applies to PostgreSQL; other dialects (SQLite in tests) use their own pool.
    """
    url = options.async_url
    pool_arguments: dict[str, int | float] = {}
    if make_url(url).get_backend_name() == "postgresql":
        pool_arguments = {
            "pool_size": options.pool_size,
            "max_overflow": options.max_overflow,
            "pool_timeout": options.pool_timeout_seconds,
            "pool_recycle": options.pool_recycle_seconds,
        }
    return create_async_engine(url, echo=options.echo, pool_pre_ping=True, **pool_arguments)


def create_session_factory(
    engine: AsyncEngine, interceptors: InterceptorOptions | None = None
) -> async_sessionmaker[AsyncSession]:
    """Creates a session factory whose sessions run the platform interceptors.

    Objects stay usable after commit (`expire_on_commit=False`), which suits async code where
    an implicit refresh would need an await. Pass `info={DOMAIN_EVENTS_STORAGE_KEY: storage}`
    when calling the factory to collect domain events into a request-scoped storage.
    """
    session_class = type("PlatformSession", (Session,), {})
    install_interceptors(session_class, interceptors or InterceptorOptions())
    return async_sessionmaker(
        engine, class_=AsyncSession, sync_session_class=session_class, expire_on_commit=False
    )
