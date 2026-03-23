"""Upload sample financial documents to Cloudinary + Postgres.

Runs after SQL seed so ``aravind@finbot.com`` (DEMO_SEED_EMAIL) has a company to attach to.
Idempotent: skips files that already exist in ``documents`` for that company.

This inserts rows into ``documents`` as *pending* (``is_embedded=false``). Embedding into
Pinecone happens when you call ``POST /api/sync-documents`` or ``POST /api/sync``.
Requires only ``CLOUDINARY_*`` env vars.
"""

from __future__ import annotations

import logging
from typing import Any

from backend.config.settings import get_settings
from backend.database.connection import SessionLocal
from backend.database.models import Document, User, Company
from backend.services.document_service import document_service

logger = logging.getLogger(__name__)

# Filenames are stable so re-runs do not duplicate rows / Cloudinary assets (overwrite=True on same public_id pattern — we use unique_name with uuid in upload, so each run would duplicate without DB check)
SEED_DOC_SPECS: list[tuple[str, str]] = [
    (
        "seed_finbot_q4_pl_summary.txt",
        """Profit and Loss Summary — FinBot (Aravind)
Period: October–December 2025

Revenue
--------
Product sales (enterprise licenses):     $4,980,000
Service & consulting revenue:            $1,550,000
Subscription & recurring revenue:          $540,000 (monthly run-rate)
Total revenue:                           $6,530,000

Operating expenses
------------------
Payroll and benefits:                    $2,310,000
Marketing and advertising:               $370,000
Rent and utilities:                      $192,000
Software and cloud (AWS, GitHub, etc.):  $124,000 (avg month)
Professional services:                   $120,000

Operating income (EBIT):                 ~$3,414,000

Notes: Figures align with paid invoices and expense ledger in the FinBot demo database.
Prepared for internal review — Aravind / FinBot leadership.
""",
    ),
    (
        "seed_finbot_expense_policy.txt",
        """Expense Policy — FinBot (Aravind)

1. Reimbursement
   Employees submit expenses within 30 days with receipt and business purpose.

2. Categories
   Travel, meals (50% deductibility where applicable), software, marketing, and training
   require manager approval over $500.

3. Corporate card
   Engineering and sales may use corporate cards for client visits and conferences.

4. Payroll
   Payroll runs monthly; bonuses are accrued in December per HR policy.

Contact: finance@finbot.com (demo)
""",
    ),
    (
        "seed_finbot_cash_flow_memo.txt",
        """Cash Flow Memo — FinBot (Aravind)
Fiscal year-to-date highlights

Operating activities
--------------------
Cash received from customers (paid invoices): strong collection on TechStart, Global Logistics,
Pinnacle Healthcare, and Riverside Restaurants accounts.

Cash paid: payroll, vendors (AWS, marketing platforms), and loan service on expansion debt.

Investing activities
--------------------
Equipment purchases (laptops, monitors) in Q4 for new hires.

Financing activities
--------------------
Scheduled principal payment on long-term expansion loan (see transaction reference LOAN-2025-12).

Liquidity: primary operating account balance healthy; AR monitored weekly.

This memo supplements the SQL ledger and invoice data in the FinBot demo environment.
""",
    ),
    (
        "seed_finbot_sample_invoice_memo.txt",
        """Invoice Summary (Memo) — FinBot (Aravind)

Reference invoices in database:
- INV-2025-0841 TechStart Inc. — PAID — Enterprise license annual + support + training
- INV-2025-0847 TechStart Inc. — SENT — License expansion 500 seats
- INV-2025-0846 NexGen Manufacturing — OVERDUE — IoT platform and integration

Payment terms: Net 30 unless otherwise stated.
Tax rates vary by jurisdiction (see invoice detail in PostgreSQL).

This text file is for RAG retrieval testing alongside structured SQL data.
""",
    ),
]


def _cloudinary_ready() -> bool:
    s = get_settings()
    return bool(s.CLOUDINARY_CLOUD_NAME and s.CLOUDINARY_API_KEY and s.CLOUDINARY_API_SECRET)


def seed_sample_documents_to_cloudinary() -> dict[str, Any]:
    """Upload sample .txt docs for the seed user’s first company; queue ``embed_uploaded_document``."""
    settings = get_settings()
    if not settings.SEED_SAMPLE_CLOUDINARY_DOCS:
        return {"skipped": True, "reason": "SEED_SAMPLE_CLOUDINARY_DOCS=false"}

    if not _cloudinary_ready():
        logger.warning(
            "Sample Cloudinary document seed skipped: set CLOUDINARY_CLOUD_NAME, "
            "CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET in .env"
        )
        return {"skipped": True, "reason": "cloudinary not configured"}

    email = (settings.DEMO_SEED_EMAIL or "").strip().lower()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            logger.warning("Sample document seed skipped: no user with email %s", email)
            return {"skipped": True, "reason": "seed user not found"}

        company = (
            db.query(Company)
            .filter(Company.user_id == user.id)
            .order_by(Company.id.asc())
            .first()
        )
        if not company:
            logger.warning("Sample document seed skipped: no company for user %s", email)
            return {"skipped": True, "reason": "no company for seed user"}

        company_id = company.id
        existing_names = {
            row[0]
            for row in db.query(Document.filename).filter(Document.company_id == company_id).all()
        }
    finally:
        db.close()

    uploaded = 0
    skipped = 0
    doc_ids: list[int] = []
    errors: list[str] = []

    for filename, text in SEED_DOC_SPECS:
        if filename in existing_names:
            skipped += 1
            continue
        body = text.encode("utf-8")
        try:
            out = document_service.upload_and_process(
                file_bytes=body,
                filename=filename,
                content_type="text/plain",
                company_id=company_id,
            )
            uploaded += 1
            if out.get("doc_db_id"):
                doc_ids.append(int(out["doc_db_id"]))
            logger.info(
                "Seeded sample document %s → Cloudinary; doc row %s is pending embedding",
                filename,
                out.get("doc_db_id"),
            )
        except Exception as e:
            err = f"{filename}: {e}"
            errors.append(err)
            logger.exception("Failed to seed document %s", filename)

    return {
        "company_id": company_id,
        "uploaded": uploaded,
        "skipped_already_present": skipped,
        "doc_db_ids": doc_ids,
        "errors": errors,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(seed_sample_documents_to_cloudinary())
