"""Entity base classes.

The bases are plain mixin-style classes that only declare attributes, so they combine with
any persistence mapping (SQLAlchemy declarative classes, dataclasses, plain classes).
Equality stays identity-based, which is what ORM identity maps expect.
"""

from datetime import datetime


class Entity[TId]:
    """An object with an identity and creation audit data."""

    id: TId
    created: datetime
    created_by: str | None


class AuditableEntity[TId](Entity[TId]):
    """An entity that also records its last modification."""

    last_modified: datetime | None
    last_modified_by: str | None
