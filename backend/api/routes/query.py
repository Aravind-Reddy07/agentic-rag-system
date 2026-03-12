import json
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.graph.workflow import rag_app
from backend.services.cache import cache_get, cache_set
from backend.services.memory import get_history, store_message
from backend.utils.guardrails import sanitize_output, validate_query

logger = logging.getLogger(__name__)
router = APIRouter()


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=5000)
    session_id: Optional[str] = None


class QueryResponse(BaseModel):
    answer: str
    citations: list = []
    session_id: str
    cached: bool = False


@router.post("/query", response_model=QueryResponse)
async def query_rag(request: QueryRequest):
    is_valid, error = validate_query(request.question)
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)

    session_id = request.session_id or "default"

    cached = cache_get("query", request.question)
    if cached:
        data = json.loads(cached)
        return QueryResponse(
            answer=data["answer"],
            citations=data.get("citations", []),
            session_id=session_id,
            cached=True,
        )

    history = get_history(session_id)
    context_question = request.question
    if history:
        recent = history[-3:]
        context_parts = [f"{m['role']}: {m['content']}" for m in recent]
        context_question = (
            "Previous conversation:\n"
            + "\n".join(context_parts)
            + f"\n\nCurrent question: {request.question}"
        )

    try:
        result = rag_app.invoke(
            {
                "question": context_question,
                "generation": "",
                "web_search": False,
                "documents": [],
                "citations": [],
                "chat_history": history,
                "session_id": session_id,
                "intent": None,
                "tool_output": None,
                "retry_count": 0,
            }
        )
    except Exception as e:
        logger.error(f"RAG pipeline error: {e}")
        raise HTTPException(status_code=500, detail="Failed to process query")

    answer = sanitize_output(result.get("generation", "No answer generated"))
    citations = result.get("citations", [])

    store_message(session_id, "user", request.question)
    store_message(session_id, "assistant", answer)

    try:
        cache_set(
            "query",
            request.question,
            json.dumps({"answer": answer, "citations": citations}),
        )
    except Exception:
        pass

    return QueryResponse(
        answer=answer,
        citations=citations,
        session_id=session_id,
    )
