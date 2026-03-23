"""Shared SQLAlchemy expressions for document embedding state (idempotent claim + catch-up)."""
from datetime import datetime, timedelta

from sqlalchemy import and_, or_


def embed_claimable_clause(Document, stale_minutes: int):
    """Rows a worker may claim: ``false`` or stale ``processing``."""
    stale_m = stale_minutes if stale_minutes and stale_minutes > 0 else 30
    cutoff = datetime.utcnow() - timedelta(minutes=stale_m)
    return or_(
        Document.is_embedded == "false",
        and_(
            Document.is_embedded == "processing",
            Document.embedding_started_at.isnot(None),
            Document.embedding_started_at < cutoff,
        ),
    )
