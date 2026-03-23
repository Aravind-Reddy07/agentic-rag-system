"""Postgres-backed chat sessions — every row is scoped to user_id (multi-tenant)."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy.orm import Session

from backend.database.connection import SessionLocal
from backend.database.models import ChatMessage, ChatSession

logger = logging.getLogger(__name__)


def _serialize_metadata(meta: Optional[dict]) -> Optional[str]:
    if not meta:
        return None
    try:
        return json.dumps(meta)
    except (TypeError, ValueError):
        return None


def _get_session_for_user(db: Session, session_id: str, user_id: int) -> Optional[ChatSession]:
    return (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
        .first()
    )


def ensure_session(
    session_id: str,
    user_id: int,
    title: str = "New Chat",
    company_id: Optional[int] = None,
) -> None:
    db = SessionLocal()
    try:
        row = db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if not row:
            db.add(
                ChatSession(
                    id=session_id,
                    user_id=user_id,
                    title=title,
                    company_id=company_id,
                )
            )
            db.commit()
        elif row.user_id is not None and row.user_id != user_id:
            logger.warning(f"ensure_session: session {session_id} owned by different user")
            return
        else:
            if row.user_id is None:
                row.user_id = user_id
            if title and title != "New Chat" and row.title == "New Chat":
                row.title = title
            if company_id is not None:
                row.company_id = company_id
            row.updated_at = datetime.utcnow()
            db.commit()
    except Exception as e:
        logger.error(f"ensure_session failed: {e}")
        db.rollback()
    finally:
        db.close()


def ensure_session_inner(
    db: Session,
    session_id: str,
    user_id: int,
    title: str = "New Chat",
    company_id: Optional[int] = None,
) -> None:
    row = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not row:
        db.add(
            ChatSession(
                id=session_id,
                user_id=user_id,
                title=title,
                company_id=company_id,
            )
        )
        db.flush()
    elif row.user_id is None:
        row.user_id = user_id
        if company_id is not None:
            row.company_id = company_id
        db.flush()
    elif row.user_id != user_id:
        raise PermissionError("Chat session belongs to another user")
    elif company_id is not None:
        row.company_id = company_id
        db.flush()


def store_message(
    session_id: str,
    user_id: int,
    role: str,
    content: str,
    metadata: Optional[dict] = None,
) -> None:
    db = SessionLocal()
    try:
        ensure_session_inner(db, session_id, user_id)
        db.add(
            ChatMessage(
                session_id=session_id,
                role=role,
                content=content,
                metadata_json=_serialize_metadata(metadata),
            )
        )
        sess = _get_session_for_user(db, session_id, user_id)
        if sess:
            sess.updated_at = datetime.utcnow()
        db.commit()
    except PermissionError as e:
        logger.error(f"store_message permission: {e}")
        db.rollback()
    except Exception as e:
        logger.error(f"store_message failed: {e}")
        db.rollback()
    finally:
        db.close()


def get_history(session_id: str, user_id: int, limit: int = 50) -> List[dict]:
    db = SessionLocal()
    try:
        if not _get_session_for_user(db, session_id, user_id):
            return []
        rows = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
            .all()
        )
        if limit and len(rows) > limit:
            rows = rows[-limit:]
        return [
            {
                "role": m.role,
                "content": m.content,
                "timestamp": m.created_at.isoformat() if m.created_at else None,
            }
            for m in rows
        ]
    finally:
        db.close()


def get_history_with_metadata(session_id: str, user_id: int, limit: int = 200) -> List[dict]:
    db = SessionLocal()
    try:
        if not _get_session_for_user(db, session_id, user_id):
            return []
        rows = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
            .all()
        )
        if limit and len(rows) > limit:
            rows = rows[-limit:]
        out = []
        for m in rows:
            item: dict[str, Any] = {
                "role": m.role,
                "content": m.content,
                "timestamp": m.created_at.isoformat() if m.created_at else None,
            }
            if m.metadata_json:
                try:
                    meta = json.loads(m.metadata_json)
                    if meta.get("citations"):
                        item["citations"] = meta["citations"]
                    if meta.get("chart_data"):
                        item["chart_data"] = meta["chart_data"]
                except json.JSONDecodeError:
                    pass
            out.append(item)
        return out
    finally:
        db.close()


def list_sessions(user_id: int, limit: int = 100) -> List[dict]:
    db = SessionLocal()
    try:
        rows = (
            db.query(ChatSession)
            .filter(ChatSession.user_id == user_id)
            .order_by(ChatSession.updated_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "session_id": r.id,
                "title": r.title,
                "company_id": r.company_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ]
    finally:
        db.close()


def bootstrap_sessions(
    user_id: int,
    session_limit: int = 80,
    messages_per_session: int = 250,
) -> List[dict]:
    db = SessionLocal()
    try:
        sessions = (
            db.query(ChatSession)
            .filter(ChatSession.user_id == user_id)
            .order_by(ChatSession.updated_at.desc())
            .limit(session_limit)
            .all()
        )
        out = []
        for s in sessions:
            msgs = (
                db.query(ChatMessage)
                .filter(ChatMessage.session_id == s.id)
                .order_by(ChatMessage.created_at.asc())
                .limit(messages_per_session)
                .all()
            )
            messages_out = []
            for m in msgs:
                item: dict = {
                    "role": m.role,
                    "content": m.content,
                    "timestamp": m.created_at.isoformat() if m.created_at else None,
                }
                if m.metadata_json:
                    try:
                        meta = json.loads(m.metadata_json)
                        if meta.get("citations"):
                            item["citations"] = meta["citations"]
                        if meta.get("chart_data"):
                            item["chart_data"] = meta["chart_data"]
                    except json.JSONDecodeError:
                        pass
                messages_out.append(item)
            out.append(
                {
                    "session_id": s.id,
                    "title": s.title,
                    "company_id": s.company_id,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                    "messages": messages_out,
                }
            )
        return out
    finally:
        db.close()


def update_session_title(session_id: str, user_id: int, title: str) -> bool:
    return update_session(session_id, user_id, title=title)


def update_session(
    session_id: str,
    user_id: int,
    *,
    title: Optional[str] = None,
    company_id: Optional[int] = None,
) -> bool:
    """Update title and/or org scope for a chat thread."""
    if title is None and company_id is None:
        return False
    db = SessionLocal()
    try:
        row = _get_session_for_user(db, session_id, user_id)
        if not row:
            return False
        if title is not None:
            row.title = title[:200]
        if company_id is not None:
            row.company_id = company_id
        row.updated_at = datetime.utcnow()
        db.commit()
        return True
    except Exception as e:
        logger.error(f"update_session: {e}")
        db.rollback()
        return False
    finally:
        db.close()


def delete_session(session_id: str, user_id: int) -> bool:
    db = SessionLocal()
    try:
        row = _get_session_for_user(db, session_id, user_id)
        if not row:
            return False
        db.delete(row)
        db.commit()
        return True
    except Exception as e:
        logger.error(f"delete_session: {e}")
        db.rollback()
        return False
    finally:
        db.close()


def format_conversation_context(history: List[dict], max_messages: int = 20) -> str:
    if not history:
        return ""
    tail = history[-max_messages:] if max_messages else history
    lines = []
    for m in tail:
        role = m.get("role", "user")
        content = (m.get("content") or "").strip()
        if not content:
            continue
        if len(content) > 4000:
            content = content[:3997] + "..."
        label = "User" if role == "user" else "Assistant"
        lines.append(f"{label}: {content}")
    return "\n".join(lines)
