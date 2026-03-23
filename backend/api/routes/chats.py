"""Persisted chat sessions — list, load messages, create, delete (production UI)."""
import logging
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from backend.api.deps import AuthContext, get_auth_context
from backend.database.connection import get_db
from backend.services.chat_repository import (
    bootstrap_sessions,
    delete_session,
    ensure_session,
    get_history_with_metadata,
    list_sessions,
    update_session,
)
from backend.services.tenancy import user_owns_company
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
router = APIRouter()


class CreateChatBody(BaseModel):
    session_id: Optional[str] = None
    title: str = Field(default="New Chat", max_length=200)
    company_id: Optional[int] = None


class PatchChatBody(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    company_id: Optional[int] = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        if not s:
            raise ValueError("title cannot be empty")
        return s

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.title is None and self.company_id is None:
            raise ValueError("Provide title and/or company_id")
        return self


class ChatSessionOut(BaseModel):
    session_id: str
    title: str
    company_id: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ChatMessageOut(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None
    citations: Optional[list] = None
    chart_data: Optional[dict] = None


class BootstrapSessionOut(BaseModel):
    session_id: str
    title: str
    company_id: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    messages: List[ChatMessageOut] = []


def _msg_out(m: dict) -> ChatMessageOut:
    return ChatMessageOut(
        role=m["role"],
        content=m["content"],
        timestamp=m.get("timestamp"),
        citations=m.get("citations"),
        chart_data=m.get("chart_data"),
    )


@router.get("/chats/bootstrap", response_model=List[BootstrapSessionOut])
async def chats_bootstrap(
    ctx: AuthContext = Depends(get_auth_context),
    sessions_limit: int = 80,
    messages_limit: int = 250,
):
    rows = bootstrap_sessions(
        ctx.user.id,
        session_limit=min(sessions_limit, 120),
        messages_per_session=min(messages_limit, 400),
    )
    return [
        BootstrapSessionOut(
            session_id=r["session_id"],
            title=r["title"],
            company_id=r.get("company_id"),
            created_at=r.get("created_at"),
            updated_at=r.get("updated_at"),
            messages=[_msg_out(m) for m in r.get("messages", [])],
        )
        for r in rows
    ]


@router.get("/chats", response_model=List[ChatSessionOut])
async def list_chat_sessions(ctx: AuthContext = Depends(get_auth_context), limit: int = 100):
    rows = list_sessions(ctx.user.id, limit=min(limit, 200))
    return [ChatSessionOut(**r) for r in rows]


@router.post("/chats", response_model=ChatSessionOut)
async def create_chat(
    body: CreateChatBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    if body.company_id is not None and not user_owns_company(db, ctx.user.id, body.company_id):
        raise HTTPException(status_code=403, detail="Not allowed for this company")
    sid = body.session_id or str(uuid.uuid4())
    ensure_session(sid, ctx.user.id, title=body.title, company_id=body.company_id)
    rows = list_sessions(ctx.user.id, limit=500)
    for r in rows:
        if r["session_id"] == sid:
            return ChatSessionOut(**r)
    return ChatSessionOut(session_id=sid, title=body.title, company_id=body.company_id)


@router.get("/chats/{session_id}/messages", response_model=List[ChatMessageOut])
async def get_messages(
    session_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    limit: int = 300,
):
    raw = get_history_with_metadata(session_id, ctx.user.id, limit=min(limit, 500))
    return [_msg_out(m) for m in raw]


@router.patch("/chats/{session_id}", response_model=ChatSessionOut)
async def patch_chat(
    session_id: str,
    body: PatchChatBody,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    if body.company_id is not None and not user_owns_company(db, ctx.user.id, body.company_id):
        raise HTTPException(status_code=403, detail="Not allowed for this company")
    ok = update_session(
        session_id,
        ctx.user.id,
        title=body.title,
        company_id=body.company_id,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Chat session not found")
    rows = list_sessions(ctx.user.id, limit=500)
    for r in rows:
        if r["session_id"] == session_id:
            return ChatSessionOut(**r)
    return ChatSessionOut(
        session_id=session_id,
        title=body.title or "New Chat",
        company_id=body.company_id,
    )


@router.delete("/chats/{session_id}")
async def remove_chat(session_id: str, ctx: AuthContext = Depends(get_auth_context)):
    if not delete_session(session_id, ctx.user.id):
        raise HTTPException(status_code=404, detail="Chat session not found")
    return {"ok": True, "session_id": session_id}
