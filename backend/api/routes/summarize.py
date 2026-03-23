import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.deps import AuthContext, get_auth_context
from backend.tools.document_search import search_documents
from backend.tools.document_summarizer import summarize_documents
from backend.utils.guardrails import validate_query

logger = logging.getLogger(__name__)
router = APIRouter()


class SummarizeRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=5000)
    top_k: int = Field(default=5, ge=1, le=20)


class SummarizeResponse(BaseModel):
    summary: str
    sources: list[str]


@router.post("/summarize", response_model=SummarizeResponse)
async def summarize(request: SummarizeRequest, ctx: AuthContext = Depends(get_auth_context)):
    is_valid, error = validate_query(request.query)
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)

    try:
        docs = search_documents(query=request.query, top_k=request.top_k, user_id=ctx.user.id)
    except Exception as e:
        logger.error(f"Retrieval error for summarize: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve documents")

    if not docs:
        return SummarizeResponse(
            summary="No relevant documents found for summarization.",
            sources=[],
        )

    try:
        summary = summarize_documents(docs)
    except Exception as e:
        logger.error(f"Summarization error: {e}")
        raise HTTPException(status_code=500, detail="Summarization failed")

    sources = list(
        {doc.metadata.get("filename", "unknown") for doc in docs}
    )

    return SummarizeResponse(summary=summary, sources=sources)
