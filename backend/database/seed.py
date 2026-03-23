"""Seed the database with one demo user, one company, and rich sample financials."""

import logging
from datetime import date, timedelta

from sqlalchemy.orm import Session

from backend.database.models import (
    Base,
    Company,
    Customer,
    Account,
    Invoice,
    InvoiceItem,
    Expense,
    Transaction,
    Payroll,
    User,
)
from backend.database.connection import engine, SessionLocal
from backend.config.settings import get_settings
from backend.api.security import hash_password
from backend.database.listeners import pause_financial_embedding_signals
from backend.services.tenancy import sync_memberships_from_company_owners

logger = logging.getLogger(__name__)


def _ensure_seed_user(db: Session) -> User:
    """Ensure the demo user exists; keep password hash in sync with `.env` on every startup.

    This fixes 401s when the DB still had a hash from an old hasher (e.g. passlib) or after
    you change ``DEMO_SEED_PASSWORD``.
    """
    settings = get_settings()
    email = (settings.DEMO_SEED_EMAIL or "").strip().lower()
    name = (settings.DEMO_SEED_FULL_NAME or "Aravind").strip()
    raw_pw = settings.DEMO_SEED_PASSWORD or ""
    if not email:
        raise ValueError("DEMO_SEED_EMAIL must be set for seed user")
    if len(raw_pw) < 8:
        raise ValueError("DEMO_SEED_PASSWORD must be at least 8 characters (same rule as /auth/register)")

    pwd = hash_password(raw_pw)

    u = db.query(User).filter(User.email == email).first()
    if u:
        u.hashed_password = pwd
        u.full_name = name or u.full_name
        u.is_active = "true"
        db.flush()
        logger.info("Seed user %s — password synced from DEMO_SEED_PASSWORD", email)
        return u

    u = User(
        email=email,
        hashed_password=pwd,
        full_name=name,
        is_active="true",
    )
    db.add(u)
    db.flush()
    logger.info("Created seed user %s", email)
    return u


def _link_orphan_companies_to_seed_user(db: Session, user: User) -> None:
    """Assign companies with no owner to the seed user (migrations / old multi-tenant DBs)."""
    for comp in db.query(Company).filter(Company.user_id.is_(None)).all():
        comp.user_id = user.id


def _ensure_finbot_demo_company_owned_by_seed_user(db: Session, user: User) -> None:
    """Keep the seeded demo org tied to the seed account (fixes register-before-seed / stale user_id)."""
    finbot = db.query(Company).filter(Company.name == "FinBot (Aravind)").first()
    if finbot and finbot.user_id != user.id:
        finbot.user_id = user.id
        logger.info("Assigned company 'FinBot (Aravind)' to seed user %s", user.email)


def _link_all_companies_to_seed_user_if_flag(db: Session, user: User) -> None:
    """Assign every company to the seed user when ``DEMO_SEED_LINK_ALL_COMPANIES`` is true."""
    if not get_settings().DEMO_SEED_LINK_ALL_COMPANIES:
        return
    n = 0
    for comp in db.query(Company).all():
        if comp.user_id != user.id:
            comp.user_id = user.id
            n += 1
    if n:
        db.flush()
        logger.warning(
            "DEMO_SEED_LINK_ALL_COMPANIES: reassigned %s company row(s) → seed user %s "
            "(turn flag off after repair if not a single-tenant demo)",
            n,
            user.email,
        )


def _ensure_seed_user_has_companies(db: Session, user: User) -> None:
    """If seed user still has no orgs, fix broken owner FKs or single-tenant demo DB."""
    if db.query(Company).filter(Company.user_id == user.id).first() is not None:
        return

    valid_user_ids = {r[0] for r in db.query(User.id).all()}
    fixed = 0
    for comp in db.query(Company).all():
        if comp.user_id is not None and comp.user_id not in valid_user_ids:
            comp.user_id = user.id
            fixed += 1
    if fixed:
        db.flush()
        logger.info("Reassigned %s company row(s) with missing owner user to seed user", fixed)

    if db.query(Company).filter(Company.user_id == user.id).first() is not None:
        return

    if db.query(User).count() == 1 and db.query(Company).count() > 0:
        for comp in db.query(Company).all():
            comp.user_id = user.id
        db.flush()
        logger.info("Single user in DB — all companies attached to seed user %s", user.email)


def seed_database():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        with pause_financial_embedding_signals():
            user = _ensure_seed_user(db)

            if db.query(Company).count() > 0:
                _link_orphan_companies_to_seed_user(db, user)
                _ensure_finbot_demo_company_owned_by_seed_user(db, user)
                _ensure_seed_user_has_companies(db, user)
                _link_all_companies_to_seed_user_if_flag(db, user)
                sync_memberships_from_company_owners(db)
                db.commit()
                logger.info(
                    "Companies already present; seed user linked (FinBot demo org + orphans / fallbacks)"
                )
            else:
                logger.info("Seeding database (1 user, 1 company, sample financials)...")

                _seed_companies(db, user.id)
                db.flush()

                _seed_acme(db, company_id=1)
                sync_memberships_from_company_owners(db)

                db.commit()
                logger.info("Database seeding complete")
    finally:
        db.close()

    _maybe_seed_sample_cloudinary_documents()


def _maybe_seed_sample_cloudinary_documents() -> None:
    """Upload sample texts to Cloudinary + Postgres.

    In manual sync mode, embedding into Pinecone happens when you call /api/sync-documents.
    """
    try:
        from backend.database.seed_documents import seed_sample_documents_to_cloudinary

        result = seed_sample_documents_to_cloudinary()
        if result.get("skipped"):
            logger.info("Cloudinary sample docs: %s", result.get("reason", result))
        else:
            logger.info(
                "Cloudinary sample docs: uploaded=%s skipped=%s pending_docs=%s",
                result.get("uploaded"),
                result.get("skipped_already_present"),
                len(result.get("doc_db_ids") or []),
            )
            if result.get("errors"):
                for e in result["errors"]:
                    logger.warning("Cloudinary seed error: %s", e)
    except Exception as e:
        logger.warning("Cloudinary sample document seed failed (worker may be down): %s", e)


# ── Companies ───────────────────────────────────────────────────────────────────

def _seed_companies(db: Session, user_id: int):
    db.add_all([
        Company(
            user_id=user_id,
            name="FinBot (Aravind)",
            industry="Enterprise Software",
            address="456 Business Ave, Suite 200",
            city="San Francisco",
            state="CA",
            zip_code="94102",
            tax_id="87-1234567",
        ),
    ])


# ═══════════════════════════════════════════════════════════════════════════════
#  Primary org — FinBot (Aravind) / enterprise software sample (~$7M/yr revenue)
# ═══════════════════════════════════════════════════════════════════════════════

def _seed_acme(db: Session, company_id: int):
    _seed_acme_customers(db, company_id)
    _seed_acme_accounts(db, company_id)
    db.flush()
    _seed_acme_invoices(db, company_id)
    _seed_acme_expenses(db, company_id)
    _seed_acme_transactions(db, company_id)
    _seed_acme_payroll(db, company_id)
    db.flush()


def _seed_acme_customers(db: Session, cid: int):
    db.add_all([
        Customer(company_id=cid, name="TechStart Inc.", email="ap@techstart.com", phone="(512) 555-0134",
                 address="789 Innovation Drive", city="Austin", state="TX", zip_code="73301",
                 customer_type="customer", company="TechStart Inc."),
        Customer(company_id=cid, name="Global Logistics Co.", email="billing@globallogistics.com", phone="(312) 555-0198",
                 address="2200 Harbor Blvd", city="Chicago", state="IL", zip_code="60601",
                 customer_type="customer", company="Global Logistics Co."),
        Customer(company_id=cid, name="Pinnacle Healthcare", email="finance@pinnaclehc.com", phone="(617) 555-0267",
                 address="45 Medical Center Way", city="Boston", state="MA", zip_code="02108",
                 customer_type="customer", company="Pinnacle Healthcare"),
        Customer(company_id=cid, name="Riverside Restaurants Group", email="accounts@riversiderg.com", phone="(213) 555-0321",
                 address="1100 Sunset Blvd, Suite 400", city="Los Angeles", state="CA", zip_code="90028",
                 customer_type="customer", company="Riverside Restaurants Group"),
        Customer(company_id=cid, name="EduBright Academy", email="purchasing@edubright.edu", phone="(206) 555-0445",
                 address="3300 Campus Road", city="Seattle", state="WA", zip_code="98101",
                 customer_type="customer", company="EduBright Academy"),
        Customer(company_id=cid, name="CloudNine Hosting", email="invoices@cloudnine.io", phone="(503) 555-0512",
                 address="800 Data Center Way", city="Portland", state="OR", zip_code="97201",
                 customer_type="vendor", company="CloudNine Hosting"),
        Customer(company_id=cid, name="Atlas Office Supplies", email="orders@atlasoffice.com", phone="(408) 555-0789",
                 address="120 Commerce Blvd", city="San Jose", state="CA", zip_code="95110",
                 customer_type="vendor", company="Atlas Office Supplies"),
        Customer(company_id=cid, name="Summit Legal Partners", email="billing@summitlegal.com", phone="(415) 555-0891",
                 address="One Embarcadero Center", city="San Francisco", state="CA", zip_code="94111",
                 customer_type="vendor", company="Summit Legal Partners"),
        Customer(company_id=cid, name="NexGen Manufacturing", email="procurement@nexgenm.com", phone="(714) 555-0934",
                 address="4500 Industrial Pkwy", city="Anaheim", state="CA", zip_code="92801",
                 customer_type="both", company="NexGen Manufacturing"),
    ])
    db.flush()


def _seed_acme_accounts(db: Session, cid: int):
    db.add_all([
        Account(company_id=cid, name="Business Checking", account_type="asset", balance=892000.00,
                description="Primary operating account at First National Bank"),
        Account(company_id=cid, name="Business Savings", account_type="asset", balance=150000.00,
                description="High-yield savings reserve"),
        Account(company_id=cid, name="Accounts Receivable", account_type="asset", balance=478500.00,
                description="Outstanding customer payments"),
        Account(company_id=cid, name="Inventory", account_type="asset", balance=245000.00,
                description="Product inventory on hand"),
        Account(company_id=cid, name="Accounts Payable", account_type="liability", balance=312000.00,
                description="Outstanding vendor payments"),
        Account(company_id=cid, name="Short-term Loan", account_type="liability", balance=100000.00,
                description="Line of credit - First National Bank"),
        Account(company_id=cid, name="Long-term Debt", account_type="liability", balance=425000.00,
                description="Business expansion loan - 5yr term"),
        Account(company_id=cid, name="Owner's Equity", account_type="equity", balance=1776000.00,
                description="Total shareholder equity"),
        Account(company_id=cid, name="Product Sales", account_type="revenue", balance=4980000.00,
                description="Revenue from product sales YTD"),
        Account(company_id=cid, name="Service Revenue", account_type="revenue", balance=1550000.00,
                description="Revenue from consulting & services YTD"),
        Account(company_id=cid, name="Payroll Expense", account_type="expense", balance=2310000.00,
                description="Salaries, wages, and benefits YTD"),
        Account(company_id=cid, name="Rent & Utilities", account_type="expense", balance=192000.00,
                description="Office and facility costs YTD"),
        Account(company_id=cid, name="Marketing", account_type="expense", balance=370000.00,
                description="Marketing and advertising YTD"),
    ])


def _seed_acme_invoices(db: Session, cid: int):
    customers = db.query(Customer).filter(Customer.company_id == cid).all()
    cust_map = {c.name: c.id for c in customers}

    invoices_data = [
        {"inv": "INV-2025-0841", "cust": "TechStart Inc.", "issue": date(2025, 10, 5), "due": date(2025, 11, 4),
         "status": "paid", "tax": 8.25, "items": [
             ("Enterprise Software License (Annual) - 200 seats", 200, 120.00),
             ("Premium Support Package (Q4)", 1, 4250.00),
             ("On-site Training (2 days)", 1, 2800.00)]},
        {"inv": "INV-2025-0842", "cust": "Global Logistics Co.", "issue": date(2025, 10, 12), "due": date(2025, 11, 11),
         "status": "paid", "tax": 10.25, "items": [
             ("Fleet Management Software (50 vehicles)", 50, 89.00),
             ("GPS Integration Module", 50, 45.00),
             ("Implementation & Setup", 1, 5500.00)]},
        {"inv": "INV-2025-0843", "cust": "Pinnacle Healthcare", "issue": date(2025, 10, 20), "due": date(2025, 11, 19),
         "status": "paid", "tax": 6.25, "items": [
             ("HIPAA-Compliant Data Platform (Annual)", 1, 36000.00),
             ("Patient Portal Customization", 40, 200.00),
             ("Compliance Audit Support", 1, 3500.00)]},
        {"inv": "INV-2025-0844", "cust": "Riverside Restaurants Group", "issue": date(2025, 11, 1), "due": date(2025, 12, 1),
         "status": "paid", "tax": 9.50, "items": [
             ("POS System License (12 locations)", 12, 299.00),
             ("Inventory Management Module", 12, 149.00),
             ("Staff Training (Remote)", 12, 350.00)]},
        {"inv": "INV-2025-0845", "cust": "EduBright Academy", "issue": date(2025, 11, 10), "due": date(2025, 12, 10),
         "status": "paid", "tax": 10.10, "items": [
             ("Learning Management System (500 students)", 500, 24.00),
             ("Content Authoring Tools", 25, 79.00),
             ("Analytics Dashboard", 1, 2400.00)]},
        {"inv": "INV-2025-0846", "cust": "NexGen Manufacturing", "issue": date(2025, 11, 25), "due": date(2025, 12, 25),
         "status": "overdue", "tax": 7.75, "items": [
             ("IoT Sensor Platform License", 100, 55.00),
             ("Real-time Dashboard Setup", 1, 8000.00),
             ("API Integration (Custom)", 1, 6500.00)]},
        {"inv": "INV-2025-0847", "cust": "TechStart Inc.", "issue": date(2025, 12, 15), "due": date(2026, 1, 14),
         "status": "sent", "tax": 8.25, "items": [
             ("Enterprise Software License (Annual) - 500 seats", 500, 120.00),
             ("Premium Support Package (Monthly)", 50, 85.00),
             ("Custom Integration Setup (Hours)", 10, 200.00),
             ("Data Migration Service", 1, 3500.00),
             ("Training Workshop (On-site, 2 days)", 1, 2800.00)]},
        {"inv": "INV-2025-0848", "cust": "Global Logistics Co.", "issue": date(2025, 12, 18), "due": date(2026, 1, 17),
         "status": "sent", "tax": 10.25, "items": [
             ("Fleet Management - License Renewal (100 vehicles)", 100, 89.00),
             ("Advanced Analytics Add-on", 1, 3200.00),
             ("24/7 Priority Support (Q1 2026)", 1, 6800.00)]},
        {"inv": "INV-2025-0849", "cust": "Pinnacle Healthcare", "issue": date(2025, 12, 22), "due": date(2026, 1, 21),
         "status": "draft", "tax": 6.25, "items": [
             ("Telehealth Module License", 1, 18000.00),
             ("EHR Integration", 1, 12000.00),
             ("Security Penetration Testing", 1, 4500.00)]},
        {"inv": "INV-2025-0850", "cust": "Riverside Restaurants Group", "issue": date(2025, 12, 28), "due": date(2026, 1, 27),
         "status": "draft", "tax": 9.50, "items": [
             ("Online Ordering Integration (12 locations)", 12, 450.00),
             ("Customer Loyalty Program Module", 12, 199.00),
             ("Mobile App Customization", 1, 8500.00)]},
    ]

    for d in invoices_data:
        items = d["items"]
        subtotal = sum(q * p for _, q, p in items)
        tax_amount = round(subtotal * d["tax"] / 100, 2)
        total = round(subtotal + tax_amount, 2)

        inv = Invoice(
            company_id=cid, invoice_number=d["inv"], customer_id=cust_map[d["cust"]],
            issue_date=d["issue"], due_date=d["due"], status=d["status"],
            subtotal=subtotal, tax_rate=d["tax"], tax_amount=tax_amount, total=total,
        )
        db.add(inv)
        db.flush()
        for desc, qty, price in items:
            db.add(InvoiceItem(invoice_id=inv.id, description=desc, quantity=qty,
                               unit_price=price, amount=round(qty * price, 2)))
    db.flush()


def _seed_acme_expenses(db: Session, cid: int):
    E = lambda **kw: Expense(company_id=cid, **kw)
    db.add_all([
        E(date=date(2025, 10, 1), category="Rent", description="Office lease - October", amount=16000.00,
          vendor="Bay Area Properties", department="General", payment_method="ACH"),
        E(date=date(2025, 10, 1), category="Software", description="AWS cloud services - October", amount=11800.00,
          vendor="Amazon Web Services", department="Engineering", payment_method="Credit Card"),
        E(date=date(2025, 10, 5), category="Marketing", description="Google Ads campaign - Q4 launch", amount=8500.00,
          vendor="Google", department="Marketing", payment_method="Credit Card"),
        E(date=date(2025, 10, 8), category="Office Supplies", description="Ergonomic keyboards & monitors (10)", amount=4200.00,
          vendor="Atlas Office Supplies", department="Engineering", payment_method="Credit Card"),
        E(date=date(2025, 10, 12), category="Insurance", description="Business liability insurance - Q4", amount=4250.00,
          vendor="Pacific Insurance Group", department="General", payment_method="ACH"),
        E(date=date(2025, 10, 15), category="Travel", description="Client visit - Global Logistics, Chicago", amount=2850.00,
          vendor="Various", department="Sales", employee="David Kim", payment_method="Corporate Card"),
        E(date=date(2025, 10, 18), category="Professional Services", description="Legal review - vendor contracts", amount=3200.00,
          vendor="Summit Legal Partners", department="General", payment_method="Check"),
        E(date=date(2025, 10, 22), category="Software", description="GitHub Enterprise - 30 seats", amount=6300.00,
          vendor="GitHub", department="Engineering", payment_method="Credit Card"),
        E(date=date(2025, 10, 25), category="Marketing", description="TechSummit 2025 conference booth", amount=12000.00,
          vendor="TechSummit Events", department="Marketing", payment_method="Wire Transfer"),
        E(date=date(2025, 10, 28), category="Utilities", description="Internet & phone - October", amount=1850.00,
          vendor="Comcast Business", department="General", payment_method="ACH"),
        E(date=date(2025, 11, 1), category="Rent", description="Office lease - November", amount=16000.00,
          vendor="Bay Area Properties", department="General", payment_method="ACH"),
        E(date=date(2025, 11, 1), category="Software", description="AWS cloud services - November", amount=12400.00,
          vendor="Amazon Web Services", department="Engineering", payment_method="Credit Card"),
        E(date=date(2025, 11, 3), category="Training", description="AWS certification - 5 engineers", amount=4500.00,
          vendor="Amazon Web Services", department="Engineering", payment_method="Credit Card"),
        E(date=date(2025, 11, 8), category="Marketing", description="LinkedIn sponsored content", amount=5200.00,
          vendor="LinkedIn", department="Marketing", payment_method="Credit Card"),
        E(date=date(2025, 11, 18), category="Professional Services", description="Annual audit prep", amount=5800.00,
          vendor="Deloitte", department="Finance", payment_method="Check"),
        E(date=date(2025, 11, 28), category="Utilities", description="Internet & phone - November", amount=1850.00,
          vendor="Comcast Business", department="General", payment_method="ACH"),
        E(date=date(2025, 12, 1), category="Rent", description="Office lease - December", amount=16000.00,
          vendor="Bay Area Properties", department="General", payment_method="ACH"),
        E(date=date(2025, 12, 1), category="Software", description="AWS cloud services - December", amount=12400.00,
          vendor="Amazon Web Services", department="Engineering", payment_method="Credit Card"),
        E(date=date(2025, 12, 3), category="Marketing", description="Year-end email + social ads", amount=6800.00,
          vendor="HubSpot", department="Marketing", payment_method="Credit Card"),
        E(date=date(2025, 12, 8), category="Equipment", description="MacBook Pro M4 (3) - new hires", amount=10500.00,
          vendor="Apple Business", department="Engineering", payment_method="Wire Transfer"),
        E(date=date(2025, 12, 10), category="Professional Services", description="Tax planning consultation", amount=2800.00,
          vendor="Deloitte", department="Finance", payment_method="Check"),
        E(date=date(2025, 12, 18), category="Meals", description="Holiday party - all staff", amount=4200.00,
          vendor="The Grand Ballroom", department="General", payment_method="Corporate Card"),
        E(date=date(2025, 12, 22), category="Shipping", description="Product shipments - December", amount=8900.00,
          vendor="FedEx Business", department="Operations", payment_method="ACH"),
        E(date=date(2025, 12, 28), category="Utilities", description="Internet & phone - December", amount=1850.00,
          vendor="Comcast Business", department="General", payment_method="ACH"),
    ])
    db.flush()


def _seed_acme_transactions(db: Session, cid: int):
    accts = {a.name: a.id for a in db.query(Account).filter(Account.company_id == cid).all()}
    custs = {c.name: c.id for c in db.query(Customer).filter(Customer.company_id == cid).all()}
    T = lambda **kw: Transaction(company_id=cid, **kw)

    db.add_all([
        T(date=date(2025, 10, 8), transaction_type="income", category="Product Sales",
          description="TechStart - INV-2025-0841 payment", amount=31347.68,
          account_id=accts["Business Checking"], customer_id=custs["TechStart Inc."], reference="INV-2025-0841"),
        T(date=date(2025, 10, 15), transaction_type="income", category="Product Sales",
          description="Global Logistics - INV-2025-0842 payment", amount=13258.75,
          account_id=accts["Business Checking"], customer_id=custs["Global Logistics Co."], reference="INV-2025-0842"),
        T(date=date(2025, 10, 20), transaction_type="income", category="Service Revenue",
          description="Consulting - NexGen Manufacturing", amount=15000.00,
          account_id=accts["Business Checking"], customer_id=custs["NexGen Manufacturing"], reference="CONS-2025-041"),
        T(date=date(2025, 10, 28), transaction_type="income", category="Product Sales",
          description="Pinnacle Healthcare - INV-2025-0843 payment", amount=50312.50,
          account_id=accts["Business Checking"], customer_id=custs["Pinnacle Healthcare"], reference="INV-2025-0843"),
        T(date=date(2025, 10, 30), transaction_type="income", category="Subscription Revenue",
          description="SaaS subscriptions - October", amount=54000.00,
          account_id=accts["Business Checking"], reference="SUB-2025-10"),
        T(date=date(2025, 11, 5), transaction_type="income", category="Product Sales",
          description="Riverside Restaurants - INV-2025-0844 payment", amount=10461.36,
          account_id=accts["Business Checking"], customer_id=custs["Riverside Restaurants Group"], reference="INV-2025-0844"),
        T(date=date(2025, 11, 12), transaction_type="income", category="Product Sales",
          description="EduBright Academy - INV-2025-0845 payment", amount=16797.35,
          account_id=accts["Business Checking"], customer_id=custs["EduBright Academy"], reference="INV-2025-0845"),
        T(date=date(2025, 11, 18), transaction_type="income", category="Service Revenue",
          description="Custom integration - TechStart Inc.", amount=22000.00,
          account_id=accts["Business Checking"], customer_id=custs["TechStart Inc."], reference="PROJ-2025-018"),
        T(date=date(2025, 11, 30), transaction_type="income", category="Subscription Revenue",
          description="SaaS subscriptions - November", amount=54000.00,
          account_id=accts["Business Checking"], reference="SUB-2025-11"),
        T(date=date(2025, 12, 5), transaction_type="income", category="Product Sales",
          description="Year-end enterprise deals - 3 new clients", amount=87000.00,
          account_id=accts["Business Checking"], reference="YE-2025-001"),
        T(date=date(2025, 12, 12), transaction_type="income", category="Service Revenue",
          description="Security audit - Pinnacle Healthcare", amount=18500.00,
          account_id=accts["Business Checking"], customer_id=custs["Pinnacle Healthcare"], reference="PROJ-2025-022"),
        T(date=date(2025, 12, 28), transaction_type="income", category="Subscription Revenue",
          description="SaaS subscriptions - December", amount=54000.00,
          account_id=accts["Business Checking"], reference="SUB-2025-12"),
        T(date=date(2025, 10, 31), transaction_type="expense", category="Payroll",
          description="October payroll - 42 employees", amount=192500.00,
          account_id=accts["Payroll Expense"], reference="PAY-2025-10"),
        T(date=date(2025, 11, 30), transaction_type="expense", category="Payroll",
          description="November payroll - 42 employees", amount=192500.00,
          account_id=accts["Payroll Expense"], reference="PAY-2025-11"),
        T(date=date(2025, 12, 31), transaction_type="expense", category="Payroll",
          description="December payroll + Q4 bonuses", amount=258925.00,
          account_id=accts["Payroll Expense"], reference="PAY-2025-12"),
        T(date=date(2025, 12, 15), transaction_type="expense", category="Loan Payment",
          description="Monthly loan payment - expansion loan", amount=8750.00,
          account_id=accts["Long-term Debt"], reference="LOAN-2025-12"),
    ])
    db.flush()


def _seed_acme_payroll(db: Session, cid: int):
    employees = [
        ("Michael Chen", "EMP001", "Engineering", "Engineering Manager", 95.00, 160),
        ("Sarah Miller", "EMP002", "Sales", "VP of Sales", 90.00, 160),
        ("David Kim", "EMP003", "Sales", "Account Executive", 55.00, 168),
        ("Jennifer Park", "EMP004", "Engineering", "Senior Software Engineer", 78.00, 170),
        ("Robert Taylor", "EMP005", "Engineering", "Senior Software Engineer", 75.00, 165),
        ("Lisa Wang", "EMP006", "Engineering", "Software Engineer", 62.00, 160),
        ("James Wilson", "EMP007", "Engineering", "Software Engineer", 60.00, 164),
        ("Amanda Foster", "EMP008", "Marketing", "Marketing Manager", 70.00, 160),
        ("Carlos Rodriguez", "EMP009", "Operations", "Operations Lead", 58.00, 160),
        ("Emily Thompson", "EMP010", "Finance", "Financial Analyst", 55.00, 160),
        ("Kevin Patel", "EMP011", "Engineering", "DevOps Engineer", 72.00, 160),
        ("Rachel Adams", "EMP012", "Engineering", "QA Engineer", 55.00, 160),
        ("Thomas Brown", "EMP013", "Sales", "Sales Representative", 48.00, 172),
        ("Nicole Martinez", "EMP014", "HR", "HR Manager", 65.00, 160),
        ("Daniel Lee", "EMP015", "Engineering", "Junior Software Engineer", 45.00, 160),
    ]
    _add_payroll(db, cid, employees, [10, 11, 12])



# ── Shared Payroll Helper ───────────────────────────────────────────────────────

def _add_payroll(db: Session, cid: int, employees: list, months: list):
    for month in months:
        period_start = date(2025, month, 1)
        if month == 12:
            period_end = date(2025, 12, 31)
        else:
            period_end = date(2025, month + 1, 1) - timedelta(days=1)
        pay_date = period_end

        for name, emp_id, dept, position, rate, hours in employees:
            gross = round(rate * hours, 2)
            if month == 12:
                gross += round(gross * 0.10, 2)

            federal = round(gross * 0.22, 2)
            state_tax = round(gross * 0.065, 2)
            ss = round(gross * 0.062, 2)
            medicare = round(gross * 0.0145, 2)
            health = 625.00
            retirement = round(gross * 0.04, 2)
            total_ded = round(federal + state_tax + ss + medicare + health + retirement, 2)
            net = round(gross - total_ded, 2)

            db.add(Payroll(
                company_id=cid, employee_name=name, employee_id=emp_id,
                department=dept, position=position,
                pay_date=pay_date, pay_period_start=period_start, pay_period_end=period_end,
                hours_worked=hours, hourly_rate=rate, gross_pay=gross,
                federal_tax=federal, state_tax=state_tax, social_security=ss, medicare=medicare,
                health_insurance=health, retirement_401k=retirement,
                total_deductions=total_ded, net_pay=net,
            ))
    db.flush()


if __name__ == "__main__":
    seed_database()
