"""Register Catalogs mappings and messaging tables on shared metadata."""

from functools import cache

from catalogs.brands.models import Brand
from catalogs.categories.models import Category
from catalogs.products.models import Product, ProductImage, ProductView
from catalogs.suppliers.models import Supplier
from platform_messaging.options import MessagingOptions
from platform_messaging.outbox import MessagingSchema
from platform_persistence_postgres.base import Base

MAPPED_CLASSES = (Brand, Category, Supplier, Product, ProductImage, ProductView)
"""Every table of the Catalogs schema; importing this module registers them all."""


@cache
def messaging_schema() -> MessagingSchema:
    """The outbox, dead-letter and inbox tables, registered once on `Base.metadata`.

    The table names are fixed here so migrations and the running service agree.
    """
    options = MessagingOptions(
        outbox_table_name="outbox", outbox_dlq_table_name="outbox_dlq", inbox_table_name="inbox"
    )
    return MessagingSchema(options, Base.metadata)
