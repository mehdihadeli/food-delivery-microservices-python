"""SQLAlchemy async persistence for PostgreSQL: repositories, unit of work, migrations."""

from platform_persistence_postgres.alembic_env import run_migrations_online
from platform_persistence_postgres.base import (
    NAMING_CONVENTION,
    AuditMixin,
    Base,
    ColumnLength,
    CreationAuditMixin,
    SoftDeleteMixin,
    VersionMixin,
    snake_case,
)
from platform_persistence_postgres.connection import ConnectionFactory
from platform_persistence_postgres.di import PostgresProvider
from platform_persistence_postgres.engine import create_engine, create_session_factory
from platform_persistence_postgres.interceptors import (
    DOMAIN_EVENTS_STORAGE_KEY,
    INCLUDE_DELETED_OPTION,
    InterceptorOptions,
    install_interceptors,
)
from platform_persistence_postgres.migrations import (
    DatabaseMigrator,
    build_alembic_config,
    migration_lifespan,
)
from platform_persistence_postgres.options import PostgresOptions
from platform_persistence_postgres.query import apply_specification, build_clause
from platform_persistence_postgres.repository import SqlAlchemyRepository
from platform_persistence_postgres.retry import is_transient_error, retry_on_transient
from platform_persistence_postgres.transaction_behavior import TransactionBehavior
from platform_persistence_postgres.unit_of_work import (
    SessionDomainEventContext,
    SqlAlchemyUnitOfWork,
)

__all__ = [
    "DOMAIN_EVENTS_STORAGE_KEY",
    "INCLUDE_DELETED_OPTION",
    "NAMING_CONVENTION",
    "AuditMixin",
    "Base",
    "ColumnLength",
    "ConnectionFactory",
    "CreationAuditMixin",
    "DatabaseMigrator",
    "InterceptorOptions",
    "PostgresOptions",
    "PostgresProvider",
    "SessionDomainEventContext",
    "SoftDeleteMixin",
    "SqlAlchemyRepository",
    "SqlAlchemyUnitOfWork",
    "TransactionBehavior",
    "VersionMixin",
    "apply_specification",
    "build_alembic_config",
    "build_clause",
    "create_engine",
    "create_session_factory",
    "install_interceptors",
    "is_transient_error",
    "migration_lifespan",
    "retry_on_transient",
    "run_migrations_online",
    "snake_case",
]
