"""SQL Query Node — fetches structured financial data from Postgres and generates charts."""
import json
import logging
from typing import Any, Optional

from backend.config.settings import get_settings
from backend.services.sql_generation import run_sql_agent
from backend.database.connection import SessionLocal
from backend.database.models import Company, Expense, Invoice, Payroll, Transaction
from backend.graph.state import GraphState

logger = logging.getLogger(__name__)
settings = get_settings()


# ── helpers ─────────────────────────────────────────────────────────────────

def _monthly_expenses(db, company_ids: list[int]) -> dict:
    if not company_ids:
        return {}
    rows = (
        db.query(Expense.date, Expense.amount, Expense.category)
        .filter(Expense.company_id.in_(company_ids))
        .all()
    )
    monthly: dict[str, float] = {}
    for row in rows:
        key = row.date.strftime("%Y-%m")
        monthly[key] = monthly.get(key, 0) + row.amount
    return dict(sorted(monthly.items()))


def _monthly_revenue(db, company_ids: list[int]) -> dict:
    if not company_ids:
        return {}
    rows = (
        db.query(Invoice.issue_date, Invoice.total)
        .filter(Invoice.company_id.in_(company_ids), Invoice.status == "paid")
        .all()
    )
    monthly: dict[str, float] = {}
    for row in rows:
        key = row.issue_date.strftime("%Y-%m")
        monthly[key] = monthly.get(key, 0) + row.total
    return dict(sorted(monthly.items()))


def _expense_by_category(db, company_ids: list[int]) -> dict:
    if not company_ids:
        return {}
    rows = (
        db.query(Expense.category, Expense.amount)
        .filter(Expense.company_id.in_(company_ids))
        .all()
    )
    cats: dict[str, float] = {}
    for row in rows:
        cats[row.category] = cats.get(row.category, 0) + row.amount
    return dict(sorted(cats.items(), key=lambda x: -x[1]))


def _invoice_status(db, company_ids: list[int]) -> dict:
    if not company_ids:
        return {}
    rows = db.query(Invoice.status, Invoice.total).filter(Invoice.company_id.in_(company_ids)).all()
    statuses: dict[str, float] = {}
    for row in rows:
        statuses[row.status] = statuses.get(row.status, 0) + row.total
    return statuses


def _payroll_by_department(db, company_ids: list[int]) -> dict:
    if not company_ids:
        return {}
    rows = (
        db.query(Payroll.department, Payroll.gross_pay)
        .filter(Payroll.company_id.in_(company_ids))
        .all()
    )
    depts: dict[str, float] = {}
    for row in rows:
        depts[row.department] = depts.get(row.department, 0) + row.gross_pay
    return dict(sorted(depts.items(), key=lambda x: -x[1]))


def _income_vs_expense(db, company_ids: list[int]) -> dict:
    if not company_ids:
        return {"Income": 0.0, "Expenses": 0.0, "Net Profit": 0.0}
    rev = sum(
        i.total
        for i in db.query(Invoice).filter(
            Invoice.company_id.in_(company_ids), Invoice.status == "paid"
        ).all()
    )
    exp = sum(e.amount for e in db.query(Expense).filter(Expense.company_id.in_(company_ids)).all())
    return {"Income": round(rev, 2), "Expenses": round(exp, 2), "Net Profit": round(rev - exp, 2)}


# ── intent detection ─────────────────────────────────────────────────────────

CHART_KEYWORDS = {
    "monthly_expenses": ["monthly expense", "expense trend", "spending over"],
    "monthly_revenue": ["monthly revenue", "revenue trend", "sales over", "income trend"],
    "expense_by_category": ["expense category", "category breakdown", "what do we spend on"],
    "invoice_status": ["invoice status", "outstanding invoices", "paid vs unpaid", "overdue"],
    "payroll_by_department": ["payroll department", "department payroll", "salary by department"],
    "income_vs_expense": ["profit", "income vs expense", "net profit", "p&l", "income statement"],
}


def _detect_chart_type(question: str) -> Optional[str]:
    q = question.lower()
    for chart_type, keywords in CHART_KEYWORDS.items():
        if any(kw in q for kw in keywords):
            return chart_type
    return None


# ── chart spec builder ────────────────────────────────────────────────────────

def _build_chart_spec(chart_type: str, data: dict) -> dict:
    """Build a Plotly-compatible chart spec dict."""
    labels = list(data.keys())
    values = list(data.values())

    if chart_type in ("monthly_expenses", "monthly_revenue"):
        return {
            "type": "bar",
            "title": "Monthly Revenue" if "revenue" in chart_type else "Monthly Expenses",
            "x": labels,
            "y": values,
            "x_label": "Month",
            "y_label": "Amount ($)",
            "color": "#2196F3" if "revenue" in chart_type else "#F44336",
        }
    elif chart_type == "expense_by_category":
        return {
            "type": "pie",
            "title": "Expenses by Category",
            "labels": labels,
            "values": values,
        }
    elif chart_type == "invoice_status":
        return {
            "type": "pie",
            "title": "Invoice Status Distribution",
            "labels": labels,
            "values": values,
        }
    elif chart_type == "payroll_by_department":
        return {
            "type": "bar",
            "title": "Payroll by Department",
            "x": labels,
            "y": values,
            "x_label": "Department",
            "y_label": "Total Gross Pay ($)",
            "color": "#9C27B0",
        }
    elif chart_type == "income_vs_expense":
        return {
            "type": "bar",
            "title": "Income vs Expenses",
            "x": list(data.keys()),
            "y": list(data.values()),
            "x_label": "Category",
            "y_label": "Amount ($)",
            "color": "#4CAF50",
        }
    return {}


def _chart_spec_from_agent_rows(rows: list[dict]) -> dict:
    """Build the same Plotly-shaped spec as _build_chart_spec from raw SQL rows."""
    if not rows or len(rows[0]) < 2:
        return {}

    keys = list(rows[0].keys())

    def _is_num(v) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    numeric_keys: list[str] = []
    for k in keys:
        if all(_is_num(r.get(k)) for r in rows):
            numeric_keys.append(k)
    if not numeric_keys:
        return {}
    label_keys = [k for k in keys if k not in numeric_keys]
    if not label_keys:
        return {}

    x_key = label_keys[0]
    for pref in ("month", "period", "date", "category", "status", "department", "name", "label"):
        found = False
        for lk in label_keys:
            if pref in lk.lower():
                x_key = lk
                found = True
                break
        if found:
            break

    y_key = numeric_keys[0]
    for pref in ("total", "sum", "amount", "expenses", "revenue", "gross", "count"):
        found = False
        for nk in numeric_keys:
            if pref in nk.lower():
                y_key = nk
                found = True
                break
        if found:
            break

    x_vals: list[str] = []
    for r in rows:
        v = r.get(x_key)
        if v is None:
            x_vals.append("")
        else:
            s = str(v)
            if len(s) >= 10 and s[4] == "-" and s[7] == "-":
                s = s[:7]
            x_vals.append(s)

    y_vals = [float(r.get(y_key) or 0) for r in rows]

    looks_like_months = bool(x_vals) and all(
        len(x) == 7 and x[4] == "-" and x[:4].isdigit() for x in x_vals if x
    )

    if (
        not looks_like_months
        and len(rows) <= 10
        and len(label_keys) == 1
        and len(numeric_keys) == 1
    ):
        return {
            "type": "pie",
            "title": f"{y_key.replace('_', ' ').title()} by {x_key.replace('_', ' ').title()}",
            "labels": x_vals,
            "values": y_vals,
        }

    title = y_key.replace("_", " ").title()
    if looks_like_months:
        title = f"Monthly {title}"

    return {
        "type": "bar",
        "title": title,
        "x": x_vals,
        "y": y_vals,
        "x_label": x_key.replace("_", " ").title(),
        "y_label": y_key.replace("_", " ").title(),
        "color": "#F44336",
    }


# ── text summary builder ──────────────────────────────────────────────────────

def _build_text_summary(chart_type: str, data: dict, company_name: str) -> str:
    if not data:
        return "No data found for your query."

    lines = [f"**{company_name} — Financial Data**\n"]

    if chart_type in ("monthly_expenses", "monthly_revenue"):
        label = "Revenue" if "revenue" in chart_type else "Expenses"
        total = sum(data.values())
        lines.append(f"**Total {label}: ${total:,.2f}**\n")
        lines.append(f"| Month | {label} |")
        lines.append("|-------|--------|")
        for month, amount in data.items():
            lines.append(f"| {month} | ${amount:,.2f} |")

    elif chart_type in ("expense_by_category",):
        total = sum(data.values())
        lines.append(f"**Total Expenses: ${total:,.2f}**\n")
        lines.append("| Category | Amount | % |")
        lines.append("|----------|--------|---|")
        for cat, amount in data.items():
            pct = (amount / total * 100) if total else 0
            lines.append(f"| {cat} | ${amount:,.2f} | {pct:.1f}% |")

    elif chart_type == "invoice_status":
        total = sum(data.values())
        lines.append(f"**Total Invoiced: ${total:,.2f}**\n")
        lines.append("| Status | Amount | % |")
        lines.append("|--------|--------|---|")
        for status, amount in data.items():
            pct = (amount / total * 100) if total else 0
            lines.append(f"| {status.title()} | ${amount:,.2f} | {pct:.1f}% |")

    elif chart_type == "payroll_by_department":
        total = sum(data.values())
        lines.append(f"**Total Payroll: ${total:,.2f}**\n")
        lines.append("| Department | Gross Pay |")
        lines.append("|------------|-----------|")
        for dept, amount in data.items():
            lines.append(f"| {dept} | ${amount:,.2f} |")

    elif chart_type == "income_vs_expense":
        lines.append(f"| Category | Amount |")
        lines.append("|----------|--------|")
        for k, v in data.items():
            lines.append(f"| **{k}** | ${v:,.2f} |")
        net = data.get("Net Profit", 0)
        emoji = "✅" if net >= 0 else "❌"
        lines.append(f"\n{emoji} **Net Profit: ${net:,.2f}**")

    return "\n".join(lines)


# ── main node ────────────────────────────────────────────────────────────────

DATA_FETCHERS = {
    "monthly_expenses": _monthly_expenses,
    "monthly_revenue": _monthly_revenue,
    "expense_by_category": _expense_by_category,
    "invoice_status": _invoice_status,
    "payroll_by_department": _payroll_by_department,
    "income_vs_expense": _income_vs_expense,
}


def sql_query(state: GraphState) -> dict:
    q = state["question"]
    ctx = (state.get("conversation_context") or "").strip()
    effective = f"{ctx}\n\nLatest user message: {q}" if ctx else q
    db = SessionLocal()

    try:
        company_ids = list(state.get("company_ids") or [])
        if not company_ids:
            msg = (
                "**No organization linked**\n\n"
                "Your account has no company data yet. Register completed onboarding "
                "or ask an administrator to assign your organization."
            )
            return {
                "generation": msg,
                "question": q,
                "documents": [],
                "citations": [{"source": "PostgreSQL", "content": "no tenant"}],
                "sql_result": "{}",
                "chart_data": "{}",
                "tool_output": msg,
                "generated_sql": None,
            }

        companies = db.query(Company).filter(Company.id.in_(company_ids)).all()
        if len(companies) == 1:
            company_name = companies[0].name
        else:
            company_name = "Your organizations: " + ", ".join(c.name for c in companies)

        if settings.SQL_AGENT_ENABLED and settings.MISTRAL_API_KEY:
            agent_out = run_sql_agent(effective, company_ids)
            if agent_out["ok"]:
                chart_spec = _chart_spec_from_agent_rows(agent_out["rows"])
                return {
                    "generation": agent_out["answer_markdown"],
                    "question": q,
                    "documents": [],
                    "citations": [
                        {
                            "source": "PostgreSQL (LLM-generated SQL)",
                            "content": (agent_out.get("generated_sql") or "")[:2000],
                        }
                    ],
                    "sql_result": json.dumps(agent_out["rows"]),
                    "chart_data": json.dumps(chart_spec),
                    "tool_output": agent_out["answer_markdown"],
                    "generated_sql": agent_out.get("generated_sql"),
                }
            logger.info("SQL agent fallback to ORM charts: %s", agent_out.get("error"))

        chart_type = _detect_chart_type(effective)

        if chart_type and chart_type in DATA_FETCHERS:
            data = DATA_FETCHERS[chart_type](db, company_ids)
            chart_spec = _build_chart_spec(chart_type, data)
            text_summary = _build_text_summary(chart_type, data, company_name)

            return {
                "generation": text_summary,
                "question": q,
                "documents": [],
                "citations": [{"source": "PostgreSQL Database", "content": f"{chart_type} data"}],
                "sql_result": json.dumps(data),
                "chart_data": json.dumps(chart_spec),
                "tool_output": text_summary,
                "generated_sql": None,
            }

        # Fallback: general financial summary
        revenue = _monthly_revenue(db, company_ids)
        expenses = _expense_by_category(db, company_ids)
        inv_status = _invoice_status(db, company_ids)

        total_rev = sum(revenue.values())
        total_exp = sum(expenses.values())

        summary = (
            f"**{company_name} — Financial Overview**\n\n"
            f"- **Total Revenue (paid invoices):** ${total_rev:,.2f}\n"
            f"- **Total Expenses:** ${total_exp:,.2f}\n"
            f"- **Net Profit:** ${total_rev - total_exp:,.2f}\n\n"
            f"**Invoice Status:**\n"
            + "\n".join(f"  - {k.title()}: ${v:,.2f}" for k, v in inv_status.items())
        )

        return {
            "generation": summary,
            "question": q,
            "documents": [],
            "citations": [{"source": "PostgreSQL Database", "content": "financial overview"}],
            "sql_result": json.dumps({"revenue": total_rev, "expenses": total_exp}),
            "chart_data": json.dumps({}),
            "tool_output": summary,
            "generated_sql": None,
        }

    except Exception as e:
        logger.error(f"SQL query node error: {e}")
        error_msg = f"I encountered an error fetching your financial data: {str(e)}"
        return {
            "generation": error_msg,
            "question": q,
            "documents": [],
            "citations": [],
            "sql_result": "{}",
            "chart_data": "{}",
            "tool_output": error_msg,
            "generated_sql": None,
        }
    finally:
        db.close()
