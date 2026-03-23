from datetime import date, datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Date,
    DateTime,
    Text,
    ForeignKey,
    Enum,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(200), default="")
    is_active = Column(String(10), default="true")  # "true" / "false"
    created_at = Column(DateTime, default=datetime.utcnow)

    companies = relationship("Company", back_populates="owner")
    chat_sessions = relationship("ChatSession", back_populates="owner")
    company_memberships = relationship(
        "UserCompanyMembership", back_populates="user", cascade="all, delete-orphan"
    )


class UserCompanyMembership(Base):
    """Many-to-many: users ↔ companies with role (teams / multi-org)."""

    __tablename__ = "user_company_memberships"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)
    role = Column(String(32), nullable=False, default="owner")  # owner, admin, viewer, ...

    user = relationship("User", back_populates="company_memberships")
    company = relationship("Company", back_populates="memberships")

    __table_args__ = (UniqueConstraint("user_id", "company_id", name="uq_user_company_membership"),)


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    industry = Column(String(100))
    address = Column(Text)
    city = Column(String(100))
    state = Column(String(50))
    zip_code = Column(String(20))
    tax_id = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="companies")
    memberships = relationship(
        "UserCompanyMembership", back_populates="company", cascade="all, delete-orphan"
    )
    customers = relationship("Customer", back_populates="company_rel")
    accounts = relationship("Account", back_populates="company_rel")
    invoices = relationship("Invoice", back_populates="company_rel")
    expenses = relationship("Expense", back_populates="company_rel")
    transactions = relationship("Transaction", back_populates="company_rel")
    payroll = relationship("Payroll", back_populates="company_rel")
    documents = relationship("Document", back_populates="company_rel")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    name = Column(String(200), nullable=False)
    email = Column(String(200))
    phone = Column(String(50))
    address = Column(Text)
    city = Column(String(100))
    state = Column(String(50))
    zip_code = Column(String(20))
    customer_type = Column(Enum("customer", "vendor", "both", name="customer_type"), default="customer")
    company = Column(String(200))
    created_at = Column(DateTime, default=datetime.utcnow)

    company_rel = relationship("Company", back_populates="customers")
    invoices = relationship("Invoice", back_populates="customer")
    transactions = relationship("Transaction", back_populates="customer")


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    name = Column(String(200), nullable=False)
    account_type = Column(
        Enum("asset", "liability", "equity", "revenue", "expense", name="account_type"),
        nullable=False,
    )
    balance = Column(Float, default=0.0)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    company_rel = relationship("Company", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account")


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    invoice_number = Column(String(50), unique=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    issue_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=False)
    status = Column(
        Enum("draft", "sent", "paid", "overdue", "cancelled", name="invoice_status"),
        default="draft",
    )
    subtotal = Column(Float, nullable=False)
    tax_rate = Column(Float, default=0.0)
    tax_amount = Column(Float, default=0.0)
    total = Column(Float, nullable=False)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    company_rel = relationship("Company", back_populates="invoices")
    customer = relationship("Customer", back_populates="invoices")
    items = relationship("InvoiceItem", back_populates="invoice", cascade="all, delete-orphan")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=False)
    description = Column(String(500), nullable=False)
    quantity = Column(Float, nullable=False)
    unit_price = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)

    invoice = relationship("Invoice", back_populates="items")


class Expense(Base):
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    date = Column(Date, nullable=False)
    category = Column(String(100), nullable=False)
    description = Column(String(500), nullable=False)
    amount = Column(Float, nullable=False)
    vendor = Column(String(200))
    department = Column(String(100))
    employee = Column(String(200))
    payment_method = Column(String(50))
    receipt_ref = Column(String(200))
    created_at = Column(DateTime, default=datetime.utcnow)

    company_rel = relationship("Company", back_populates="expenses")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    date = Column(Date, nullable=False)
    transaction_type = Column(Enum("income", "expense", name="txn_type"), nullable=False)
    category = Column(String(100), nullable=False)
    description = Column(String(500), nullable=False)
    amount = Column(Float, nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id"))
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    reference = Column(String(200))
    created_at = Column(DateTime, default=datetime.utcnow)

    company_rel = relationship("Company", back_populates="transactions")
    account = relationship("Account", back_populates="transactions")
    customer = relationship("Customer", back_populates="transactions")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    filename = Column(String(500), nullable=False)
    content_type = Column(String(100))
    file_size = Column(Integer)
    doc_type = Column(String(100), default="general")
    cloudinary_url = Column(Text, nullable=False)
    cloudinary_public_id = Column(String(500), nullable=False)
    is_embedded = Column(String(10), default="false")
    """``false`` | ``processing`` (claimed by worker) | ``true``."""
    embedding_started_at = Column(DateTime, nullable=True)
    """Set when a worker claims the row; used for stale ``processing`` recovery."""
    text_extracted = Column(Text)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    company_rel = relationship("Company", back_populates="documents")


class Payroll(Base):
    __tablename__ = "payroll"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    employee_name = Column(String(200), nullable=False)
    employee_id = Column(String(50), nullable=False)
    department = Column(String(100), nullable=False)
    position = Column(String(200))
    pay_date = Column(Date, nullable=False)
    pay_period_start = Column(Date, nullable=False)
    pay_period_end = Column(Date, nullable=False)
    hours_worked = Column(Float, default=0.0)
    hourly_rate = Column(Float, default=0.0)
    gross_pay = Column(Float, nullable=False)
    federal_tax = Column(Float, default=0.0)
    state_tax = Column(Float, default=0.0)
    social_security = Column(Float, default=0.0)
    medicare = Column(Float, default=0.0)
    health_insurance = Column(Float, default=0.0)
    retirement_401k = Column(Float, default=0.0)
    total_deductions = Column(Float, nullable=False)
    net_pay = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    company_rel = relationship("Company", back_populates="payroll")


class ChatSession(Base):
    """Persisted chat thread for multi-session UI and production history."""

    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)
    """When set, RAG/SQL for this thread is scoped to this org (multi-company users)."""
    title = Column(String(200), nullable=False, default="New Chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", back_populates="chat_sessions")
    messages = relationship(
        "ChatMessage",
        back_populates="session_rel",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id",
    )


class ChatMessage(Base):
    """Single turn in a chat; metadata_json holds citations / chart_data for UI replay."""

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("chat_sessions.id"), nullable=False, index=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    metadata_json = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

    session_rel = relationship("ChatSession", back_populates="messages")
