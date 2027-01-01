"""Semantic and hybrid product search endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from eshop.catalog import load_name
from eshop.models.menu_item_vector import MenuItemVector
from eshop.models.search_result import SearchResult
from platform_vectordb import SemanticSearch

router = APIRouter()


def get_search(request: Request) -> SemanticSearch:
    """Return the search service built during application startup."""
    search_service: SemanticSearch = request.app.state.search
    return search_service


@router.get("/search")
async def search(
    search_service: Annotated[SemanticSearch, Depends(get_search)],
    q: Annotated[str, Query(min_length=1, max_length=200, description="Customer search text.")],
    keywords: Annotated[list[str] | None, Query(description="Keywords for hybrid ranking.")] = None,
) -> SearchResult:
    if keywords:
        result = await search_service.hybrid_search(
            q,
            keywords=keywords,
            vector_type=MenuItemVector,
            loader=load_name,
            threshold=0.1,
        )
        return SearchResult(matches=result.data, explanation=result.ai_explanation_message or "")
    dense = await search_service.semantic_search(
        q, vector_type=MenuItemVector, loader=load_name, threshold=0.1
    )
    return SearchResult(matches=dense.data, explanation="Dense vector ranking.")
