"""Declarative base, column mixins and shared column constants."""

import re
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Integer, MetaData, String, event, false
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
"""Deterministic constraint names, so Alembic can drop and alter them on every database."""

UUID_GENERATOR_EXTENSION = "uuid-ossp"
UUID_ALGORITHM = "uuid_generate_v4()"
DATE_ALGORITHM = "now()"

PRICE_PRECISION = 18
PRICE_SCALE = 2


class ColumnLength:
    """Standard string lengths."""

    TINY = 15
    SHORT = 25
    NORMAL = 50
    MEDIUM = 100
    LONG = 250
    EXTRA_LONG = 500


_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def snake_case(name: str) -> str:
    """`OrderItem` -> `order_item`."""
    return _CAMEL_BOUNDARY.sub("_", name).lower()


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base with snake_case table names and deterministic constraint names."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    @declared_attr.directive
    @classmethod
    def __tablename__(cls) -> str:
        return snake_case(cls.__name__)


class CreationAuditMixin:
    """Creation audit columns, filled by the session interceptors."""

    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_by: Mapped[str | None] = mapped_column(String(ColumnLength.LONG), default=None)


class AuditMixin(CreationAuditMixin):
    """Creation and last-modification audit columns, filled by the session interceptors."""

    last_modified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_modified_by: Mapped[str | None] = mapped_column(String(ColumnLength.LONG), default=None)


class SoftDeleteMixin:
    """Rows are flagged instead of removed and hidden from ORM selects.

    Pass `execution_options(include_deleted=True)` to a select to see flagged rows.
    """

    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class VersionMixin:
    """Optimistic-concurrency version.

    The value starts at -1 (no committed events). The session interceptors increase it once
    per flush that carries uncommitted domain events, and the UPDATE is guarded by the old
    value, so a concurrent writer makes the flush fail with `StaleDataError`.
    """

    original_version: Mapped[int] = mapped_column(Integer, default=-1)

    @declared_attr.directive
    @classmethod
    def __mapper_args__(cls) -> dict[str, object]:
        return {"version_id_col": cls.original_version, "version_id_generator": False}


@event.listens_for(VersionMixin, "init", propagate=True)
def _start_version(_target: object, _args: tuple[object, ...], kwargs: dict[str, object]) -> None:
    """Gives new instances the initial version before their first flush."""
    kwargs.setdefault("original_version", -1)
