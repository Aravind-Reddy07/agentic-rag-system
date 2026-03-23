import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.deps import AuthContext, get_auth_context
from backend.tools.document_search import search_documents
from backend.utils.guardrails import validate_query

logger = logging.getLogger(__name__)
router = APIRouter()


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=5000)
    top_k: int = Field(default=5, ge=1, le=20)
    source_filter: Optional[str] = None


class SearchResult(BaseModel):
    content: str
    source: str
    filename: str
    score: float


class SearchResponse(BaseModel):
    results: list[SearchResult]
    total: int


@router.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest, ctx: AuthContext = Depends(get_auth_context)):
    is_valid, error = validate_query(request.query)
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)

    try:
        docs = search_documents(
            query=request.query,
            top_k=request.top_k,
            source_filter=request.source_filter,
            user_id=ctx.user.id,
        )
    except Exception as e:
        logger.error(f"Search error: {e}")
        raise HTTPException(status_code=500, detail="Search failed")

    results = [
        SearchResult(
            content=doc.page_content,
            source=doc.metadata.get("source", "unknown"),
            filename=doc.metadata.get("filename", "unknown"),
            score=doc.metadata.get("score", 0.0),
        )
        for doc in docs
    ]

    return SearchResponse(results=results, total=len(results))
