import json
import logging
from typing import List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.deps import AuthContext, get_auth_context
from backend.config.settings import get_settings
from backend.database.connection import get_db
from backend.database.models import ChatSession
from backend.graph.workflow import rag_app
from backend.services.cache import cache_get, cache_set
from backend.services.memory import format_conversation_context, get_history, store_message
from backend.services.tenancy import user_owns_company
from backend.utils.guardrails import sanitize_output, validate_query

logger = logging.getLogger(__name__)
router = APIRouter()
_settings = get_settings()


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=5000)
    session_id: Optional[str] = None
    """Scope SQL/RAG to one org (optional). Must be a company the user can access."""
    company_id: Optional[int] = None


def _effective_company_ids(
    db: Session,
    ctx: AuthContext,
    session_id: str,
    requested_company_id: Optional[int],
) -> List[int]:
    base = list(ctx.company_ids)
    if not base:
        return []
    if requested_company_id is not None:
        if user_owns_company(db, ctx.user.id, requested_company_id):
            return [requested_company_id]
        raise HTTPException(status_code=403, detail="Not allowed for this company")
    row = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == ctx.user.id)
        .first()
    )
    if row and row.company_id is not None and user_owns_company(db, ctx.user.id, row.company_id):
        return [row.company_id]
    return base


class QueryResponse(BaseModel):
    answer: str
    citations: list = []
    session_id: str
    cached: bool = False
    chart_data: Optional[dict] = None
    # ORM chart path returns a dict; SQL agent returns a list of row dicts.
    sql_result: Optional[Union[dict, list]] = None
    generated_sql: Optional[str] = None


@router.post("/query", response_model=QueryResponse)
async def query_rag(
    request: QueryRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    is_valid, error = validate_query(request.question)
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)

    session_id = request.session_id or "default"
    uid = ctx.user.id
    effective_cids = _effective_company_ids(db, ctx, session_id, request.company_id)

    history = get_history(session_id, uid, limit=200)
    conversation_context = format_conversation_context(
        history,
        max_messages=_settings.CHAT_CONTEXT_MAX_MESSAGES,
    )

    # Response cache only for single-turn (multi-turn answers depend on history)
    cache_key = f"u{uid}:{session_id}:{tuple(effective_cids)}:{request.question}"
    if not history:
        cached = cache_get("query", cache_key)
        if cached:
            data = json.loads(cached)
            return QueryResponse(
                answer=data["answer"],
                citations=data.get("citations", []),
                session_id=session_id,
                cached=True,
                chart_data=data.get("chart_data"),
                sql_result=data.get("sql_result"),
                generated_sql=data.get("generated_sql"),
            )

    try:
        result = rag_app.invoke(
            {
                "question": request.question,
                "conversation_context": conversation_context,
                "generation": "",
                "web_search": False,
                "documents": [],
                "citations": [],
                "chat_history": history,
                "session_id": session_id,
                "user_id": uid,
                "company_ids": effective_cids,
                "intent": None,
                "tool_output": None,
                "retry_count": 0,
                "sql_result": None,
                "chart_data": None,
                "generated_sql": None,
            }
        )
    except Exception as e:
        logger.error(f"RAG pipeline error: {e}")
        raise HTTPException(status_code=500, detail="Failed to process query")

    answer = sanitize_output(result.get("generation", "No answer generated"))
    citations = result.get("citations", [])

    chart_data = None
    sql_result = None
    raw_chart = result.get("chart_data")
    raw_sql = result.get("sql_result")

    if raw_chart:
        try:
            chart_data = json.loads(raw_chart) if isinstance(raw_chart, str) else raw_chart
            if not chart_data:
                chart_data = None
        except Exception:
            chart_data = None

    if raw_sql:
        try:
            sql_result = json.loads(raw_sql) if isinstance(raw_sql, str) else raw_sql
        except Exception:
            sql_result = None

    generated_sql = result.get("generated_sql")

    meta = None
    if citations or chart_data is not None:
        meta = {}
        if citations:
            meta["citations"] = citations
        if chart_data is not None:
            meta["chart_data"] = chart_data

    store_message(session_id, uid, "user", request.question)
    store_message(session_id, uid, "assistant", answer, metadata=meta)

    if not history:
        try:
            cache_set(
                "query",
                cache_key,
                json.dumps({
                    "answer": answer,
                    "citations": citations,
                    "chart_data": chart_data,
                    "sql_result": sql_result,
                    "generated_sql": generated_sql,
                }),
            )
        except Exception:
            pass

    return QueryResponse(
        answer=answer,
        citations=citations,
        session_id=session_id,
        chart_data=chart_data,
        sql_result=sql_result,
        generated_sql=generated_sql,
    )
