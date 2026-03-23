"""SQLAlchemy session hooks.

In the current “manual sync” mode we do NOT enqueue Celery embedding jobs on commit.
Embedding into Pinecone happens when you call the sync endpoint(s).

We keep the session hooks file so older DBs can still register safely, but the
dispatch portion is intentionally disabled.
"""

from __future__ import annotations

import contextvars
import logging
from contextlib import contextmanager

from sqlalchemy import event
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_financial_signals_enabled: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "finbot_financial_embed_signals", default=True
)
PENDING_KEY = "_finbot_financial_embed_pending"


def financial_signals_enabled() -> bool:
    return _financial_signals_enabled.get()


@contextmanager
def pause_financial_embedding_signals():
    """Use around bulk DB seed / migrations so ORM inserts do not enqueue Celery."""
    token = _financial_signals_enabled.set(False)
    try:
        yield
    finally:
        _financial_signals_enabled.reset(token)


_listeners_registered = False


def register_financial_embedding_listeners() -> None:
    """Register once at app import (see ``connection.py``)."""
    global _listeners_registered
    if _listeners_registered:
        return
    _listeners_registered = True

    from backend.database.models import Customer, Expense, Invoice, Payroll, Transaction

    @event.listens_for(Session, "after_flush")
    def _collect_financial_for_embed(session: Session, flush_context) -> None:
        if not financial_signals_enabled():
            return
        pending: set[tuple[str, int]] = session.info.setdefault(PENDING_KEY, set())
        for obj in session.new:
            if not hasattr(obj, "id") or obj.id is None:
                continue
            if isinstance(obj, Invoice):
                pending.add(("invoice", obj.id))
            elif isinstance(obj, Expense):
                pending.add(("expense", obj.id))
            elif isinstance(obj, Payroll):
                pending.add(("payroll", obj.id))
            elif isinstance(obj, Transaction):
                pending.add(("transaction", obj.id))
            elif isinstance(obj, Customer):
                pending.add(("customer", obj.id))

    @event.listens_for(Session, "after_commit")
    def _dispatch_financial_embed_tasks(session: Session) -> None:
        # Manual mode: do nothing.
        # We still clear the pending set so memory doesn't grow across transactions.
        _ = session.info.pop(PENDING_KEY, None)

    @event.listens_for(Session, "after_rollback")
    def _clear_financial_embed_pending(session: Session) -> None:
        session.info.pop(PENDING_KEY, None)
