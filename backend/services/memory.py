"""Chat memory — Postgres + user isolation."""
from backend.services.chat_repository import (
    bootstrap_sessions,
    delete_session,
    ensure_session,
    format_conversation_context,
    get_history,
    get_history_with_metadata,
    list_sessions,
    store_message,
    update_session_title,
)

__all__ = [
    "store_message",
    "get_history",
    "get_history_with_metadata",
    "list_sessions",
    "update_session_title",
    "delete_session",
    "ensure_session",
    "format_conversation_context",
    "bootstrap_sessions",
    "clear_history",
]


def clear_history(session_id: str, user_id: int) -> None:
    delete_session(session_id, user_id)
