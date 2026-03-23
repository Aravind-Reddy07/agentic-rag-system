import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.api.deps import AuthContext, get_auth_context
from backend.database.connection import get_db
from backend.database.models import Company, Customer, Account, Invoice, Expense, Transaction, Payroll, Document
from backend.database.sync import sync_user_to_vectorstore
from backend.services.tenancy import user_owns_company

logger = logging.getLogger(__name__)
router = APIRouter()


def _embed_pending_documents_for_ctx(ctx: AuthContext, *, max_documents: int = 200) -> dict:
    """Embed up to `max_documents` pending `documents` rows synchronously.

    Manual mode: no Celery/RabbitMQ. Uses the same atomic claim logic as the worker.
    """
    from backend.database.connection import SessionLocal
    from backend.database.models import Document
    from backend.retrieval.document_embed_runner import run_embed_uploaded_document

    company_ids = list(ctx.company_ids or [])
    if not company_ids:
        return {"embedded": 0, "skipped": 0, "failed": 0, "batch_size": 0}

    db = SessionLocal()
    try:
        pending_ids = [
            row[0]
            for row in (
                db.query(Document.id)
                .filter(Document.company_id.in_(company_ids), Document.is_embedded != "true")
                .limit(max_documents)
                .all()
            )
        ]
    finally:
        db.close()

    embedded = 0
    skipped = 0
    failed = 0
    errors: list[dict] = []

    for did in pending_ids:
        try:
            out = run_embed_uploaded_document(int(did))
            st = out.get("status")
            if st in ("success", "already_embedded"):
                embedded += 1
            else:
                skipped += 1
        except Exception as e:
            failed += 1
            errors.append({"doc_db_id": did, "error": str(e)})

    return {
        "embedded": embedded,
        "skipped": skipped,
        "failed": failed,
        "batch_size": len(pending_ids),
        "errors": errors[:20],
    }


@router.post("/sync")
async def sync_database(ctx: AuthContext = Depends(get_auth_context), async_mode: bool = False):
    """Re-index this user's financial rows into the vector store (tenant-scoped).

    Manual mode: this route runs synchronously.
    """
    try:
        # 1) Re-index structured financial data (Pinecone) for tenant
        result = sync_user_to_vectorstore(ctx.user.id)
        # 2) Embed any pending uploaded docs for tenant
        docs_result = _embed_pending_documents_for_ctx(ctx, max_documents=500)
        return {
            "message": "Your organizations synced (structured + pending documents)",
            **result,
            "documents_embedding": docs_result,
        }
    except Exception as e:
        logger.error(f"Sync failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/sync-documents")
async def sync_documents(
    ctx: AuthContext = Depends(get_auth_context),
    max_documents: int = 200,
):
    """Embed unembedded documents synchronously for your tenant."""
    docs_result = _embed_pending_documents_for_ctx(ctx, max_documents=max_documents)
    return {
        "message": "Document embedding completed (manual sync)",
        "user_id": ctx.user.id,
        **docs_result,
    }


@router.post("/sync-cloudinary")
async def sync_cloudinary(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    company_id: Optional[int] = None,
    queue_embedding: bool = False,
    include_legacy_root: bool = False,
):
    """Sync Cloudinary → Postgres: per-company folders ``finbot-docs/{company_id}/``.

    With ``company_id=None``, scans **every** company folder.

    ``include_legacy_root=True`` (only with ``company_id``): also ingest flat
    ``finbot-docs/filename`` into that company (migration from old layout).
    """
    from backend.services.document_service import document_service

    if company_id is not None and not user_owns_company(db, ctx.user.id, company_id):
        raise HTTPException(status_code=403, detail="Not allowed for this company")

    try:
        result = document_service.sync_cloudinary_to_postgres(
            company_id=company_id,
            include_legacy_root=include_legacy_root,
        )
        if result.get("error"):
            raise HTTPException(status_code=400, detail=result["error"])
        out = {
            "message": f"Cloudinary → Postgres: {result['inserted']} new document(s) inserted (listed {result['listed']})",
            **result,
        }
        # Manual mode: optionally embed synchronously right away (no background queue).
        if queue_embedding and result.get("new_document_ids"):
            from backend.retrieval.document_embed_runner import run_embed_uploaded_document

            embedded = 0
            failed = 0
            errors: list[dict] = []
            for did in result.get("new_document_ids") or []:
                try:
                    out_emb = run_embed_uploaded_document(int(did))
                    if out_emb.get("status") in ("success", "already_embedded"):
                        embedded += 1
                except Exception as e:
                    failed += 1
                    errors.append({"doc_db_id": did, "error": str(e)})
            out["documents_embedding_now"] = {"embedded": embedded, "failed": failed, "errors": errors[:20]}
        return out
    except Exception as e:
        logger.exception("sync_cloudinary failed")
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail=f"Sync failed: {e}. Check Cloudinary credentials and prefix.")


@router.get("/task-status/{task_id}")
async def task_status(task_id: str):
    """Check the status of a document embedding row (legacy endpoint)."""
    from backend.services.document_service import document_service
    return document_service.get_task_status(task_id)


@router.get("/overview")
async def data_overview(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    """Get a summary of financial data for the authenticated user's organizations only."""
    companies = []
    if not ctx.company_ids:
        return {"total_companies": 0, "companies": []}

    for comp in db.query(Company).filter(Company.id.in_(ctx.company_ids)).all():
        cid = comp.id

        total_income = (
            db.query(func.sum(Transaction.amount))
            .filter(Transaction.company_id == cid, Transaction.transaction_type == "income")
            .scalar() or 0
        )
        total_expenses_txn = (
            db.query(func.sum(Transaction.amount))
            .filter(Transaction.company_id == cid, Transaction.transaction_type == "expense")
            .scalar() or 0
        )

        invoices_by_status = {}
        for status, total in (
            db.query(Invoice.status, func.sum(Invoice.total))
            .filter(Invoice.company_id == cid)
            .group_by(Invoice.status)
            .all()
        ):
            invoices_by_status[status] = round(total, 2)

        expense_by_category = {}
        for cat, total in (
            db.query(Expense.category, func.sum(Expense.amount))
            .filter(Expense.company_id == cid)
            .group_by(Expense.category)
            .order_by(func.sum(Expense.amount).desc())
            .all()
        ):
            expense_by_category[cat] = round(total, 2)

        total_payroll = (
            db.query(func.sum(Payroll.gross_pay))
            .filter(Payroll.company_id == cid)
            .scalar() or 0
        )

        companies.append({
            "company": comp.name,
            "industry": comp.industry,
            "customers": db.query(Customer).filter(
                Customer.company_id == cid, Customer.customer_type.in_(["customer", "both"])
            ).count(),
            "vendors": db.query(Customer).filter(
                Customer.company_id == cid, Customer.customer_type.in_(["vendor", "both"])
            ).count(),
            "accounts": db.query(Account).filter(Account.company_id == cid).count(),
            "total_invoices": db.query(Invoice).filter(Invoice.company_id == cid).count(),
            "invoices_by_status": invoices_by_status,
            "total_income": round(total_income, 2),
            "total_expenses": round(total_expenses_txn, 2),
            "net_income": round(total_income - total_expenses_txn, 2),
            "expense_breakdown": expense_by_category,
            "total_payroll_gross": round(total_payroll, 2),
            "employees": db.query(Payroll.employee_id).filter(Payroll.company_id == cid).distinct().count(),
            "transactions": db.query(Transaction).filter(Transaction.company_id == cid).count(),
            "documents_total": db.query(Document).filter(Document.company_id == cid).count(),
            "documents_embedded": db.query(Document).filter(
                Document.company_id == cid, Document.is_embedded == "true"
            ).count(),
            "documents_pending": db.query(Document).filter(
                Document.company_id == cid,
                Document.is_embedded != "true",
            ).count(),
        })

    return {
        "total_companies": len(companies),
        "companies": companies,
    }
