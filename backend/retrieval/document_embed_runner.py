"""Synchronous document → vector embedding (shared by manual sync and DB sync).

Atomic claim on ``documents`` avoids double-embed on retries / duplicate tasks.
"""
from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import update

from backend.config.settings import get_settings
from backend.database.connection import SessionLocal
from backend.database.embed_filters import embed_claimable_clause
from backend.database.models import Company, Document
from backend.retrieval.ingestion import ingest_from_bytes
from backend.retrieval.vectorstore import upsert_documents
from backend.services.cloudinary_storage import download_file

logger = logging.getLogger(__name__)


def _revert_document_embed_claim(doc_id: int) -> None:
    """Release a ``processing`` row after failure so catch-up / retries can reclaim it."""
    db = SessionLocal()
    try:
        db.execute(
            update(Document)
            .where(Document.id == doc_id, Document.is_embedded == "processing")
            .values(is_embedded="false", embedding_started_at=None)
        )
        db.commit()
    finally:
        db.close()


def run_embed_uploaded_document(doc_id: int) -> dict:
    """Embed one ``documents`` row; raises on failure after reverting the claim.

    Uses an atomic claim (``false`` or stale ``processing`` → ``processing``) so retries
    and duplicate tasks do not double-embed.
    """
    settings = get_settings()
    stale_m = getattr(settings, "EMBEDDING_STALE_PROCESSING_MINUTES", 30) or 30
    now = datetime.utcnow()
    claim_clause = embed_claimable_clause(Document, stale_m)

    db = SessionLocal()
    try:
        res = db.execute(
            update(Document)
            .where(Document.id == doc_id, claim_clause)
            .values(is_embedded="processing", embedding_started_at=now)
        )
        if res.rowcount == 0:
            db.rollback()
            doc = db.query(Document).filter(Document.id == doc_id).first()
            if not doc:
                logger.warning("Document %s not found — skipping", doc_id)
                return {"status": "not_found", "doc_id": doc_id}
            if doc.is_embedded == "true":
                logger.info("Document %s already embedded — skipping", doc_id)
                return {"status": "already_embedded", "doc_id": doc_id}
            logger.info(
                "Document %s already claimed by another worker (processing) — skipping",
                doc_id,
            )
            return {"status": "claimed_by_other_worker", "doc_id": doc_id}
        db.commit()
    finally:
        db.close()

    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            _revert_document_embed_claim(doc_id)
            return {"status": "not_found", "doc_id": doc_id}

        logger.info("[Embed] Document %s: %s", doc_id, doc.filename)

        file_bytes = download_file(doc.cloudinary_url)
        if not file_bytes:
            raise RuntimeError(f"Failed to download {doc.filename} from Cloudinary")

        chunks = ingest_from_bytes(
            file_bytes=file_bytes,
            filename=doc.filename,
            cloudinary_url=doc.cloudinary_url,
        )
        comp = db.query(Company).filter(Company.id == doc.company_id).first()
        uid = comp.user_id if comp else None
        for ch in chunks:
            ch.metadata["company_id"] = doc.company_id
            if uid is not None:
                ch.metadata["user_id"] = uid
        num_vectors = upsert_documents(chunks)

        doc.is_embedded = "true"
        doc.embedding_started_at = None
        doc.doc_type = chunks[0].metadata.get("doc_type", "general") if chunks else doc.doc_type
        doc.text_extracted = " ".join(c.page_content for c in chunks)[:10000]
        db.commit()

        logger.info("[Embed] Embedded %s: %s vectors", doc.filename, num_vectors)
        return {"status": "success", "doc_id": doc_id, "vectors": num_vectors}

    except Exception:
        db.rollback()
        _revert_document_embed_claim(doc_id)
        raise
    finally:
        db.close()
