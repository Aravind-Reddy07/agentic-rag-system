"""Centralized Document Service — single source of truth for document lifecycle.

Manual sync mode:
- Upload / Cloudinary webhook inserts a row into Postgres (`documents`)
- Embedding into Pinecone happens only when you call the sync endpoint
  (e.g. `POST /api/sync-documents`).
"""
import logging
import os
from typing import Optional

from backend.database.connection import SessionLocal
from backend.database.models import Document, Company
from backend.services.cloudinary_storage import (
    upload_file as cloudinary_upload,
    list_resources as cloudinary_list_resources,
    DEFAULT_DOCS_PREFIX,
    company_folder,
    company_id_from_public_id,
    is_legacy_flat_public_id,
)

logger = logging.getLogger(__name__)


class DocumentService:
    """Handles the full document lifecycle: upload → store (pending) → embed on sync."""

    def upload_and_process(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        company_id: int = 1,
    ) -> dict:
        """Upload file → Cloudinary → save metadata to Postgres.

        Embedding is done later via `POST /api/sync-documents`.
        """
        # 1. Upload to Cloudinary
        import uuid
        file_id = str(uuid.uuid4())[:8]
        unique_name = f"{file_id}_{filename}"

        cloud_result = cloudinary_upload(
            file_bytes=file_bytes,
            filename=unique_name,
            content_type=content_type,
            company_id=company_id,
        )

        # 2. Save metadata to Postgres (is_embedded = "false")
        db = SessionLocal()
        try:
            company = db.query(Company).filter(Company.id == company_id).first()
            if not company:
                first = db.query(Company).first()
                company_id = first.id if first else 1

            doc_record = Document(
                company_id=company_id,
                filename=filename,
                content_type=content_type,
                file_size=len(file_bytes),
                doc_type="pending",
                cloudinary_url=cloud_result["url"],
                cloudinary_public_id=cloud_result["public_id"],
                is_embedded="false",
            )
            db.add(doc_record)
            db.commit()
            db.refresh(doc_record)
            doc_id = doc_record.id
        finally:
            db.close()

        return {
            "file_id": file_id,
            "doc_db_id": doc_id,
            "filename": filename,
            "cloudinary_url": cloud_result["url"],
            "status": "pending",
            "message": "File uploaded. Embedding will run when you click sync-documents.",
        }

    def save_platform_document(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        company_id: int,
    ) -> dict:
        """Invoices, exports, generated PDFs — same pipeline as user upload (Postgres pending)."""
        return self.upload_and_process(
            file_bytes=file_bytes,
            filename=filename,
            content_type=content_type,
            company_id=company_id,
        )

    def on_record_created(self, record_type: str, record_id: int):
        """Manual mode: financial-record embeddings are triggered by sync endpoints, not here."""
        logger.info(
            "Manual sync mode: skipping embedding dispatch for %s:%s",
            record_type,
            record_id,
        )
        return None

    def on_invoice_created(self, invoice_id: int):
        return self.on_record_created("invoice", invoice_id)

    def on_expense_created(self, expense_id: int):
        return self.on_record_created("expense", expense_id)

    def on_payroll_created(self, payroll_id: int):
        return self.on_record_created("payroll", payroll_id)

    def on_transaction_created(self, transaction_id: int):
        return self.on_record_created("transaction", transaction_id)

    def on_customer_created(self, customer_id: int):
        return self.on_record_created("customer", customer_id)

    def get_task_status(self, task_id: str) -> dict:
        """Legacy endpoint compatibility.

        In manual mode, task_id is not a background-queue id. If it's actually a `documents.id`,
        we return the embedding state for that row.
        """
        try:
            doc_id = int(task_id)
        except (TypeError, ValueError):
            return {"status": "unknown", "detail": "Background embedding tasks disabled in manual mode"}

        db = SessionLocal()
        try:
            doc = db.query(Document).filter(Document.id == doc_id).first()
            if not doc:
                return {"status": "not_found", "doc_db_id": doc_id}
            return {
                "status": doc.is_embedded,
                "doc_db_id": doc_id,
                "filename": doc.filename,
            }
        finally:
            db.close()

    def _ingest_cloudinary_resources(
        self,
        db,
        resources: list,
        company_id: int,
    ) -> tuple[int, list[int]]:
        """Insert missing Document rows for listed Cloudinary resources."""
        public_ids = [r.get("public_id") for r in resources if r.get("public_id")]
        existing: set[str] = set()
        if public_ids:
            existing = {
                row[0]
                for row in db.query(Document.cloudinary_public_id)
                .filter(Document.cloudinary_public_id.in_(public_ids))
                .all()
            }
        inserted = 0
        new_document_ids: list[int] = []
        for r in resources:
            public_id = r.get("public_id")
            if not public_id or public_id in existing:
                continue
            secure_url = r.get("secure_url") or ""
            if not secure_url:
                continue
            filename = os.path.basename(public_id) or public_id
            doc = Document(
                company_id=company_id,
                filename=filename,
                content_type=r.get("format") or "application/octet-stream",
                file_size=r.get("bytes"),
                doc_type="general",
                cloudinary_url=secure_url,
                cloudinary_public_id=public_id,
                is_embedded="false",
            )
            db.add(doc)
            db.flush()
            new_document_ids.append(doc.id)
            existing.add(public_id)
            inserted += 1
        return inserted, new_document_ids

    def sync_cloudinary_to_postgres(
        self,
        company_id: Optional[int] = None,
        include_legacy_root: bool = False,
    ) -> dict:
        """List Cloudinary assets and insert missing rows into Postgres.

        - **Per-tenant paths:** ``finbot-docs/{company_id}/...`` (used by app uploads).
        - **company_id set:** sync that company's folder; optional ``include_legacy_root`` pulls
          flat ``finbot-docs/filename`` into that company (one-time migration).
        - **company_id None:** sync **every** company folder ``finbot-docs/{id}/``.
        """
        db = SessionLocal()
        new_document_ids: list[int] = []
        inserted_total = 0
        listed_total = 0
        prefixes_used: list[str] = []
        try:
            if company_id is not None:
                if not db.query(Company).filter(Company.id == company_id).first():
                    return {
                        "listed": 0,
                        "inserted": 0,
                        "new_document_ids": [],
                        "error": f"company_id {company_id} not found",
                    }
                company_ids = [company_id]
            else:
                company_ids = [r[0] for r in db.query(Company.id).order_by(Company.id).all()]
                if not company_ids:
                    company_ids = [1]

            for cid in company_ids:
                prefix = company_folder(cid)
                resources = cloudinary_list_resources(prefix=prefix, resource_type="raw")
                listed_total += len(resources)
                prefixes_used.append(prefix)
                n, ids = self._ingest_cloudinary_resources(db, resources, cid)
                inserted_total += n
                new_document_ids.extend(ids)

            if include_legacy_root and company_id is not None:
                all_under_root = cloudinary_list_resources(
                    prefix=DEFAULT_DOCS_PREFIX, resource_type="raw"
                )
                legacy_only = [r for r in all_under_root if is_legacy_flat_public_id(r.get("public_id") or "")]
                listed_total += len(legacy_only)
                prefixes_used.append(f"{DEFAULT_DOCS_PREFIX} (legacy flat only)")
                n, ids = self._ingest_cloudinary_resources(db, legacy_only, company_id)
                inserted_total += n
                new_document_ids.extend(ids)

            db.commit()
            logger.info(
                "Sync Cloudinary → Postgres: %s new document(s), listed=%s prefixes=%s",
                inserted_total,
                listed_total,
                prefixes_used,
            )
            return {
                "listed": listed_total,
                "inserted": inserted_total,
                "new_document_ids": new_document_ids,
                "company_id": company_id,
                "company_ids_scanned": company_ids,
                "prefixes": prefixes_used,
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def ingest_cloudinary_upload_notification(
        self,
        public_id: str,
        secure_url: str,
        default_company_id: int = 1,
        fmt: Optional[str] = None,
        bytes_size: Optional[int] = None,
    ) -> dict:
        """Webhook path: create Document row if missing.

        Embedding is queued for manual sync, not Celery.
        """
        inferred = company_id_from_public_id(public_id)
        cid = inferred if inferred is not None else int(default_company_id)

        db = SessionLocal()
        try:
            if not db.query(Company).filter(Company.id == cid).first():
                first_c = db.query(Company).order_by(Company.id.asc()).first()
                if not first_c:
                    return {"status": "error", "detail": "no company in database"}
                cid = first_c.id

            if db.query(Document).filter(Document.cloudinary_public_id == public_id).first():
                return {"status": "already_exists", "public_id": public_id, "company_id": cid}

            filename = os.path.basename(public_id) or public_id
            doc = Document(
                company_id=cid,
                filename=filename,
                content_type=fmt or "application/octet-stream",
                file_size=bytes_size,
                doc_type="general",
                cloudinary_url=secure_url,
                cloudinary_public_id=public_id,
                is_embedded="false",
            )
            db.add(doc)
            db.commit()
            db.refresh(doc)
            doc_id = doc.id
        finally:
            db.close()

        logger.info("Webhook ingest %s → doc id=%s (pending embed)", public_id, doc_id)
        return {
            "status": "inserted",
            "public_id": public_id,
            "document_id": doc_id,
            "company_id": cid,
            "task_id": None,
        }


document_service = DocumentService()
