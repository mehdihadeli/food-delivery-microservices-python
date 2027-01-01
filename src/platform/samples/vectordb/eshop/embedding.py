"""Local keyword embedder used as a demo stand-in for a real embedding provider."""

import re
from collections.abc import Sequence

VOCABULARY = ("pizza", "salad", "vegetarian", "cheese", "tomato", "chicken")


class LocalEmbedder:
    """Map text to a binary vector over `VOCABULARY`; use a real provider for semantic search."""

    async def embed(self, text: str) -> list[float]:
        words = set(re.findall(r"[a-z]+", text.lower()))
        return [float(word in words) for word in VOCABULARY]

    async def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        return [await self.embed(text) for text in texts]
