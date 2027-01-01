"""Column types shared by the Catalogs mappings."""

from enum import StrEnum

from sqlalchemy import Enum

from platform_persistence_postgres.base import ColumnLength


def enum_column[E: StrEnum](enum_type: type[E]) -> Enum:
    """A text column holding the enum values (for example `grocery_product`), not the names."""
    return Enum(
        enum_type,
        native_enum=False,
        length=ColumnLength.NORMAL,
        values_callable=lambda members: [member.value for member in members],
    )
