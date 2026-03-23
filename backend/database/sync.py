"""Sync database records to Pinecone vector store.

Converts structured SQL data into text documents that the RAG pipeline can search.
This is the bridge between the SQL database and the vector store — similar to how
a QuickBooks integration would periodically sync financial data for AI access.
"""

import logging
from typing import List

from langchain_core.documents import Document
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.database.connection import SessionLocal
from backend.database.embed_filters import embed_claimable_clause
from backend.database.models import (
    Company,
    Customer,
    Account,
    Invoice,
    InvoiceItem,
    Expense,
    Transaction,
    Payroll,
    Document as DocModel,
)
from backend.retrieval.vectorstore import upsert_documents, delete_by_source, delete_by_user_and_source

logger = logging.getLogger(__name__)

SYNC_SOURCE = "finbot_database"


def _tenant_meta(db: Session, company_id: int) -> dict:
    """Pinecone + retriever isolation: tie vectors to owner user."""
    row = db.query(Company).filter(Company.id == company_id).first()
    m: dict = {"company_id": company_id}
    if row and row.user_id is not None:
        m["user_id"] = row.user_id
    return m


def _get_company_name(db: Session, company_id: int) -> str:
    company = db.query(Company).filter(Company.id == company_id).first()
    return company.name if company else "Unknown"


def _customers_to_docs(db: Session) -> List[Document]:
    docs = []
    for c in db.query(Customer).all():
        company_name = _get_company_name(db, c.company_id)
        text = (
            f"Customer/Vendor Record — {company_name}\n"
            f"Name: {c.name}\n"
            f"Company: {c.company or c.name}\n"
            f"Type: {c.customer_type}\n"
            f"Email: {c.email}\n"
            f"Phone: {c.phone}\n"
            f"Address: {c.address}, {c.city}, {c.state} {c.zip_code}\n"
        )
        docs.append(
            Document(
                page_content=text,
                metadata={
                    **_tenant_meta(db, c.company_id),
                    "source": SYNC_SOURCE,
                    "filename": f"customers_{company_name}",
                    "doc_type": "customer_record",
                },
            )
        )
    return docs


def _accounts_to_docs(db: Session) -> List[Document]:
    docs = []
    companies = db.query(Company).all()
    for comp in companies:
        accounts = db.query(Account).filter(Account.company_id == comp.id).all()
        lines = [f"Chart of Accounts — {comp.name}\n"]
        for a in accounts:
            lines.append(f"  {a.name} ({a.account_type}): ${a.balance:,.2f} — {a.description}")
        docs.append(
            Document(
                page_content="\n".join(lines),
                metadata={
                    **_tenant_meta(db, comp.id),
                    "source": SYNC_SOURCE,
                    "filename": f"accounts_{comp.name}",
                    "doc_type": "balance_sheet",
                },
            )
        )
    return docs


def _invoices_to_docs(db: Session) -> List[Document]:
    docs = []
    for inv in db.query(Invoice).all():
        items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id == inv.id).all()
        customer = db.query(Customer).filter(Customer.id == inv.customer_id).first()
        company_name = _get_company_name(db, inv.company_id)

        items_text = "\n".join(
            f"  - {it.description}: {it.quantity} × ${it.unit_price:,.2f} = ${it.amount:,.2f}"
            for it in items
        )
        text = (
            f"Invoice: {inv.invoice_number} — {company_name}\n"
            f"Customer: {customer.name if customer else 'Unknown'}\n"
            f"Issue Date: {inv.issue_date}\n"
            f"Due Date: {inv.due_date}\n"
            f"Status: {inv.status.upper()}\n"
            f"Items:\n{items_text}\n"
            f"Subtotal: ${inv.subtotal:,.2f}\n"
            f"Tax ({inv.tax_rate}%): ${inv.tax_amount:,.2f}\n"
            f"Total: ${inv.total:,.2f}\n"
        )
        docs.append(
            Document(
                page_content=text,
                metadata={
                    **_tenant_meta(db, inv.company_id),
                    "source": SYNC_SOURCE,
                    "filename": f"invoice_{inv.invoice_number}",
                    "doc_type": "invoice",
                },
            )
        )
    return docs


def _expenses_to_docs(db: Session) -> List[Document]:
    docs = []
    for comp in db.query(Company).all():
        expenses = (
            db.query(Expense)
            .filter(Expense.company_id == comp.id)
            .order_by(Expense.date)
            .all()
        )
        current_month = None
        month_expenses = []

        for exp in expenses:
            month_key = exp.date.strftime("%Y-%m")
            if month_key != current_month:
                if current_month and month_expenses:
                    docs.append(_build_expense_doc(db, comp.id, comp.name, current_month, month_expenses))
                current_month = month_key
                month_expenses = []
            month_expenses.append(exp)

        if current_month and month_expenses:
            docs.append(_build_expense_doc(db, comp.id, comp.name, current_month, month_expenses))

    return docs


def _build_expense_doc(db: Session, company_id: int, company: str, month: str, expenses: list) -> Document:
    total = sum(e.amount for e in expenses)
    by_category = {}
    for e in expenses:
        by_category.setdefault(e.category, []).append(e)

    lines = [f"Expense Report — {company} — {month}\n", f"Total Expenses: ${total:,.2f}\n"]
    for cat, items in sorted(by_category.items()):
        cat_total = sum(i.amount for i in items)
        lines.append(f"\n{cat}: ${cat_total:,.2f}")
        for item in items:
            vendor_str = f" (vendor: {item.vendor})" if item.vendor else ""
            lines.append(f"  - {item.date} | {item.description}{vendor_str} — ${item.amount:,.2f}")

    return Document(
        page_content="\n".join(lines),
        metadata={
            **_tenant_meta(db, company_id),
            "source": SYNC_SOURCE,
            "filename": f"expenses_{company}_{month}",
            "doc_type": "expense_report",
        },
    )


def _transactions_to_docs(db: Session) -> List[Document]:
    docs = []
    for comp in db.query(Company).all():
        txns = (
            db.query(Transaction)
            .filter(Transaction.company_id == comp.id)
            .order_by(Transaction.date)
            .all()
        )
        current_month = None
        month_txns = []

        for txn in txns:
            month_key = txn.date.strftime("%Y-%m")
            if month_key != current_month:
                if current_month and month_txns:
                    docs.append(_build_txn_doc(db, comp.id, comp.name, current_month, month_txns))
                current_month = month_key
                month_txns = []
            month_txns.append(txn)

        if current_month and month_txns:
            docs.append(_build_txn_doc(db, comp.id, comp.name, current_month, month_txns))

    return docs


def _build_txn_doc(db: Session, company_id: int, company: str, month: str, txns: list) -> Document:
    income = sum(t.amount for t in txns if t.transaction_type == "income")
    expense = sum(t.amount for t in txns if t.transaction_type == "expense")

    lines = [
        f"Transaction Ledger — {company} — {month}\n",
        f"Total Income: ${income:,.2f}",
        f"Total Expenses: ${expense:,.2f}",
        f"Net: ${income - expense:,.2f}\n",
    ]
    for txn in txns:
        sign = "+" if txn.transaction_type == "income" else "-"
        ref = f" [Ref: {txn.reference}]" if txn.reference else ""
        lines.append(f"  {txn.date} | {sign}${txn.amount:,.2f} | {txn.category} | {txn.description}{ref}")

    return Document(
        page_content="\n".join(lines),
        metadata={
            **_tenant_meta(db, company_id),
            "source": SYNC_SOURCE,
            "filename": f"transactions_{company}_{month}",
            "doc_type": "cash_flow",
        },
    )


def _payroll_to_docs(db: Session) -> List[Document]:
    docs = []
    for comp in db.query(Company).all():
        records = (
            db.query(Payroll)
            .filter(Payroll.company_id == comp.id)
            .order_by(Payroll.pay_date, Payroll.employee_name)
            .all()
        )
        current_period = None
        period_records = []

        for rec in records:
            period_key = rec.pay_date.strftime("%Y-%m")
            if period_key != current_period:
                if current_period and period_records:
                    docs.append(_build_payroll_doc(db, comp.id, comp.name, current_period, period_records))
                current_period = period_key
                period_records = []
            period_records.append(rec)

        if current_period and period_records:
            docs.append(_build_payroll_doc(db, comp.id, comp.name, current_period, period_records))

    return docs


def _build_payroll_doc(db: Session, company_id: int, company: str, month: str, records: list) -> Document:
    total_gross = sum(r.gross_pay for r in records)
    total_net = sum(r.net_pay for r in records)
    total_tax = sum(r.federal_tax + r.state_tax + r.social_security + r.medicare for r in records)

    lines = [
        f"Payroll Summary — {company} — {month}\n",
        f"Employees: {len(records)}",
        f"Total Gross Pay: ${total_gross:,.2f}",
        f"Total Taxes Withheld: ${total_tax:,.2f}",
        f"Total Benefits & Deductions: ${total_gross - total_net - total_tax:,.2f}",
        f"Total Net Pay: ${total_net:,.2f}\n",
        "Employee Details:",
    ]
    for r in records:
        lines.append(
            f"  {r.employee_name} ({r.department}, {r.position}) — "
            f"Gross: ${r.gross_pay:,.2f}, Net: ${r.net_pay:,.2f} | {r.hours_worked}h @ ${r.hourly_rate}/hr"
        )

    return Document(
        page_content="\n".join(lines),
        metadata={
            **_tenant_meta(db, company_id),
            "source": SYNC_SOURCE,
            "filename": f"payroll_{company}_{month}",
            "doc_type": "payroll",
        },
    )


def sync_documents_from_cloudinary() -> dict:
    """Fetch unembedded documents from Cloudinary, extract text, chunk, embed → Pinecone.

    Uses the same atomic claim logic as manual sync (``backend.retrieval.document_embed_runner``).
    """
    from backend.retrieval.document_embed_runner import run_embed_uploaded_document

    settings = get_settings()
    stale_m = getattr(settings, "EMBEDDING_STALE_PROCESSING_MINUTES", 30) or 30
    clause = embed_claimable_clause(DocModel, stale_m)

    db = SessionLocal()
    try:
        pending_ids = [row[0] for row in db.query(DocModel.id).filter(clause).all()]
    finally:
        db.close()

    if not pending_ids:
        logger.info("No unembedded documents found")
        return {"documents_processed": 0, "vectors_stored": 0}

    total_vectors = 0
    processed = 0

    for doc_id in pending_ids:
        try:
            out = run_embed_uploaded_document(int(doc_id))
            if out.get("status") == "success":
                processed += 1
                total_vectors += int(out.get("vectors") or 0)
        except Exception as e:
            logger.error("Failed to process document %s: %s", doc_id, e)

    return {
        "documents_processed": processed,
        "vectors_stored": total_vectors,
        "skipped": len(pending_ids) - processed,
    }


def _collect_structured_docs(db: Session) -> List[Document]:
    all_docs: List[Document] = []
    all_docs.extend(_customers_to_docs(db))
    all_docs.extend(_accounts_to_docs(db))
    all_docs.extend(_invoices_to_docs(db))
    all_docs.extend(_expenses_to_docs(db))
    all_docs.extend(_transactions_to_docs(db))
    all_docs.extend(_payroll_to_docs(db))
    return all_docs


def sync_user_to_vectorstore(user_id: int) -> dict:
    """Re-index structured financial text for one tenant only."""
    logger.info(f"Sync user {user_id} → vector store")
    delete_by_user_and_source(user_id, SYNC_SOURCE)
    db = SessionLocal()
    try:
        all_docs = _collect_structured_docs(db)
        user_docs = [
            d
            for d in all_docs
            if d.metadata.get("user_id") is not None
            and int(d.metadata["user_id"]) == int(user_id)
        ]
        num_vectors = upsert_documents(user_docs) if user_docs else 0
        return {
            "user_id": user_id,
            "total_documents": len(user_docs),
            "vectors_stored": num_vectors,
        }
    finally:
        db.close()


def sync_all_to_vectorstore() -> dict:
    """Pull all financial data from DB and sync to Pinecone (all tenants).

    Clears prior `finbot_database` vectors per user, then re-upserts with tenant metadata.
    Also processes any unembedded documents from Cloudinary.
    """
    db = SessionLocal()
    summary = {}
    try:
        logger.info("Starting database → vector store sync (all tenants)...")

        # Wipe prior structured DB sync (source=finbot_database). Upload/embed sources differ.
        delete_by_source(SYNC_SOURCE)

        all_docs = _collect_structured_docs(db)
        num_vectors = upsert_documents(all_docs) if all_docs else 0

        companies = [c.name for c in db.query(Company).all()]
        summary = {
            "total_documents": len(all_docs),
            "vectors_stored": num_vectors,
            "companies": companies,
            "tables_synced": [
                "companies", "customers", "accounts", "invoices",
                "expenses", "transactions", "payroll",
            ],
        }
        logger.info(f"Sync complete: {len(all_docs)} documents → {num_vectors} vectors")
    finally:
        db.close()

    doc_sync = sync_documents_from_cloudinary()
    summary["cloudinary_docs_processed"] = doc_sync["documents_processed"]
    summary["cloudinary_vectors_added"] = doc_sync["vectors_stored"]

    return summary
