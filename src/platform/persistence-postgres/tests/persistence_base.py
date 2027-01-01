"""Declarative base for persistence test models.

Importable via the `pythonpath` setting in the root pyproject `[tool.pytest.ini_options]`.

Test models must not register on the production `Base.metadata`: it is shared by every package
loaded in the same process, so test tables would leak into other packages' metadata checks.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase, declared_attr

from platform_persistence_postgres.base import NAMING_CONVENTION, snake_case


class PersistenceTestBase(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    @declared_attr.directive
    @classmethod
    def __tablename__(cls) -> str:
        return snake_case(cls.__name__)
