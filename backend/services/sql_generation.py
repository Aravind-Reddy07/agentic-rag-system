"""LLM-generated SQL for Postgres: generate, validate, execute (read-only)."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_mistralai import ChatMistralAI
from sqlalchemy import text

from backend.config.settings import get_settings
from backend.database.connection import engine

logger = logging.getLogger(__name__)

settings = get_settings()

# Whitelist: only these tables may appear (substring check after normalize).
ALLOWED_TABLES = frozenset(
    {
        "expenses",
        "invoices",
        "invoice_items",
        "transactions",
        "payroll",
        "customers",
        "accounts",
        "companies",
    }
)

FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER|CREATE|GRANT|REVOKE|COPY|"
    r"EXECUTE|CALL|PREPARE|LISTEN|NOTIFY|SET\s+ROLE|SET\s+SESSION)\b",
    re.IGNORECASE | re.DOTALL,
)

MAX_SQL_LEN = 8000
MAX_ROWS = 500


def _json_safe_value(v: Any) -> Any:
    """Convert Postgres/psycopg2 values to JSON-serializable types."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, UUID):
        return str(v)
    if isinstance(v, (bytes, memoryview)):
        return bytes(v).decode("utf-8", errors="replace")
    return v


def json_safe_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: _json_safe_value(v) for k, v in row.items()} for row in rows]

SCHEMA_FOR_LLM = """
PostgreSQL schema (FinBot demo — read-only SELECT only):

- companies (id, name, industry, city, state, ...)
- customers (id, company_id, name, email, customer_type, ...)
- expenses (id, company_id, date, category, description, amount, vendor, department, ...)
- invoices (id, company_id, customer_id, invoice_number, issue_date, due_date, status, subtotal, tax_rate, tax_amount, total, ...)
- invoice_items (id, invoice_id, description, quantity, unit_price, amount)
- transactions (id, company_id, date, transaction_type, category, description, amount, account_id, customer_id, reference, ...)
- payroll (id, company_id, employee_name, department, gross_pay, pay_date, ...)
- accounts (id, company_id, name, account_type, balance, ...)

Use lowercase unquoted identifiers for table names. Date columns are `date` or `issue_date` (type DATE).
"""


def _strip_code_fences(raw: str) -> str:
    s = raw.strip()
    if s.startswith("```"):
        s = s[3:]
        if s.lower().startswith("sql"):
            s = s[3:].lstrip()
        s = s.split("```", 1)[0].strip()
    return s.strip()


def _append_limit(sql: str) -> str:
    s = sql.rstrip().rstrip(";")
    if re.search(r"\blimit\s+\d+\s*$", s, re.IGNORECASE):
        return s + ";"
    return s + f" LIMIT {MAX_ROWS};"


def validate_generated_sql(sql: str, company_ids: list[int]) -> tuple[bool, str]:
    """Return (ok, error_message)."""
    if not company_ids:
        return False, "company_ids required"
    s = sql.strip()
    if len(s) > MAX_SQL_LEN:
        return False, "SQL too long"
    if ";" in s.rstrip(";"):
        return False, "Only a single SQL statement is allowed"
    s = s.rstrip().rstrip(";")

    if FORBIDDEN_SQL.search(s):
        return False, "Disallowed SQL keyword detected"

    if not re.match(r"^\s*SELECT\b", s, re.IGNORECASE | re.DOTALL):
        return False, "Query must be a single SELECT"

    low = s.lower()
    for bad in ("--", "/*", "*/", "xp_", "pg_sleep", "dblink", "lo_import"):
        if bad in low:
            return False, "Disallowed token in SQL"

    for tbl in re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)\b", s, re.IGNORECASE):
        if tbl.lower() not in ALLOWED_TABLES:
            return False, f"Table not allowed: {tbl}"

    # Tenant scope: company_id must be restricted to the caller's orgs.
    ids_sorted = sorted(company_ids)
    if len(ids_sorted) == 1:
        cid = ids_sorted[0]
        scoped = (
            re.search(rf"company_id\s*=\s*{cid}\b", s, re.IGNORECASE)
            or re.search(
                rf"company_id\s+in\s*\(\s*{cid}\s*\)",
                s,
                re.IGNORECASE,
            )
        )
        if not scoped:
            return False, "Query must filter company_id to the allowed organization"
    else:
        m = re.search(r"company_id\s+in\s*\(([^)]+)\)", s, re.IGNORECASE)
        if not m:
            return False, "Query must contain company_id IN (...) matching allowed orgs"
        parts = [p.strip() for p in m.group(1).split(",")]
        try:
            in_set = {int(p) for p in parts if p.isdigit() or (p and p[0] in "-+" and p[1:].isdigit())}
        except ValueError:
            return False, "Invalid company_id IN list"
        if set(ids_sorted) != in_set:
            return False, "company_id IN must exactly match allowed company ids"

    return True, ""


def generate_sql_with_llm(question: str, company_ids: list[int]) -> str:
    """Ask Mistral for one SELECT scoped to company_id."""
    if not settings.MISTRAL_API_KEY:
        raise RuntimeError("MISTRAL_API_KEY not set")

    ids_literal = ",".join(str(i) for i in sorted(company_ids))
    llm = ChatMistralAI(
        model=settings.MISTRAL_MODEL,
        temperature=0,
        api_key=settings.MISTRAL_API_KEY,
    )
    sys = SystemMessage(
        content=(
            "You write exactly one PostgreSQL SELECT query. No comments. No explanations.\n"
            "Rules:\n"
            "- SELECT only; no CTEs that bypass filters.\n"
            f"- You MUST restrict rows with: company_id IN ({ids_literal}) on every table that has company_id "
            "(use WHERE or AND in JOINs).\n"
            "- Use only tables from the schema below.\n"
            "- Prefer clear column aliases for aggregates.\n"
            + SCHEMA_FOR_LLM
        )
    )
    human = HumanMessage(
        content=f"User question:\n{question}\n\nOutput only the SQL query, nothing else."
    )
    out = llm.invoke([sys, human])
    raw = out.content if hasattr(out, "content") else str(out)
    return _strip_code_fences(raw)


def execute_readonly_sql(sql: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Run validated SQL; returns rows as dicts and column names."""
    base = sql.rstrip().rstrip(";")
    safe = _append_limit(base).rstrip().rstrip(";")

    with engine.connect() as conn:
        with conn.begin():
            try:
                conn.execute(text("SET TRANSACTION READ ONLY"))
            except Exception:
                logger.debug("READ ONLY transaction not set; relying on validation + DB user perms")
            result = conn.execute(text(safe))
            cols = list(result.keys())
            rows = [dict(row._mapping) for row in result.fetchall()]
            return rows, cols


def run_sql_agent(question: str, company_ids: list[int]) -> dict[str, Any]:
    """
    Generate SQL via LLM, validate, execute.

    Returns keys: ok, generated_sql, rows, columns, error, answer_markdown
    """
    try:
        gen = generate_sql_with_llm(question, company_ids)
    except Exception as e:
        logger.exception("SQL LLM generation failed")
        return {
            "ok": False,
            "generated_sql": None,
            "rows": [],
            "columns": [],
            "error": str(e),
            "answer_markdown": "",
        }

    ok, err = validate_generated_sql(gen, company_ids)
    if not ok:
        logger.warning("SQL validation failed: %s | sql=%s", err, gen[:500])
        return {
            "ok": False,
            "generated_sql": gen,
            "rows": [],
            "columns": [],
            "error": err,
            "answer_markdown": "",
        }

    try:
        rows, cols = execute_readonly_sql(gen)
        rows = json_safe_rows(rows)
    except Exception as e:
        logger.exception("SQL execution failed")
        return {
            "ok": False,
            "generated_sql": gen,
            "rows": [],
            "columns": [],
            "error": f"Execution error: {e}",
            "answer_markdown": "",
        }

    # Short markdown table for chat (truncate wide results)
    lines = ["**SQL agent result** (read-only)\n"]
    lines.append(f"```sql\n{gen.strip()}\n```\n")
    if not rows:
        lines.append("_No rows returned._")
    else:
        show = rows[:50]
        header = "| " + " | ".join(str(c) for c in cols) + " |"
        sep = "|" + "|".join("---" for _ in cols) + "|"
        lines.append(header)
        lines.append(sep)
        for r in show:
            vals = []
            for c in cols:
                v = r.get(c)
                s = "" if v is None else str(v)
                if len(s) > 80:
                    s = s[:77] + "..."
                vals.append(s.replace("|", "\\|"))
            lines.append("| " + " | ".join(vals) + " |")
        if len(rows) > 50:
            lines.append(f"\n_Showing 50 of {len(rows)} rows._")

    return {
        "ok": True,
        "generated_sql": gen.strip(),
        "rows": rows,
        "columns": cols,
        "error": "",
        "answer_markdown": "\n".join(lines),
    }
