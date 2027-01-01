"""Loads the demo catalog into a vector store at startup."""

from uuid import UUID

from eshop.catalog import PRODUCTS
from eshop.embedding import LocalEmbedder
from eshop.models.menu_item_vector import MenuItemVector
from platform_vectordb import DataIngestor, VectorStore


async def ingest_catalog(store: VectorStore) -> None:
    ingestor = DataIngestor(store=store, embedder=LocalEmbedder(), entity_type=MenuItemVector)
    await ingestor.ingest_many(
        [
            MenuItemVector(id=UUID(int=product.id), description=product.name, category="menu")
            for product in PRODUCTS
        ]
    )
