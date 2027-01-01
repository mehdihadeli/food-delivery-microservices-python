"""Embeds entities and writes them to a vector store."""

from collections.abc import Sequence
from logging import getLogger

from platform_ai import Embedder
from platform_vectordb.options import VectorEntity, collection_name_for
from platform_vectordb.store import VectorRecord, VectorStore

logger = getLogger(__name__)


class DataIngestor[TVector: VectorEntity]:
    """Ingests vector entities into the collection named after their type.

    The ``description`` of each entity is embedded and stored as its vector.
    """

    def __init__(
        self,
        *,
        store: VectorStore,
        embedder: Embedder,
        entity_type: type[TVector],
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._entity_type = entity_type
        self._collection = collection_name_for(entity_type)

    @property
    def collection(self) -> str:
        """Name of the collection this ingestor writes to."""
        return self._collection

    async def ingest(self, entity: TVector) -> None:
        """Embed and store one entity."""
        await self.ingest_many([entity])

    async def ingest_many(self, entities: Sequence[TVector]) -> None:
        """Embed and store several entities with a single embedding call."""
        if not entities:
            return
        texts = [entity.description or "" for entity in entities]
        vectors = await self._embedder.embed_many(texts)
        await self._store.ensure_collection(
            self._collection,
            vector_size=len(vectors[0]),
            full_text_fields=self._entity_type.full_text_fields,
        )
        await self._store.upsert(
            self._collection,
            [
                VectorRecord(
                    id=entity.id,
                    vector=vector,
                    payload=entity.model_dump(mode="json", exclude={"vector"}),
                )
                for entity, vector in zip(entities, vectors, strict=True)
            ],
        )
        logger.debug("Ingested %d records into '%s'", len(entities), self._collection)

    async def delete(self, entity: TVector) -> None:
        """Remove one entity from the collection."""
        await self._store.delete(self._collection, [entity.id])
