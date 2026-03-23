from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_mistralai import ChatMistralAI
from pydantic import BaseModel, Field

from backend.config.settings import get_settings

settings = get_settings()


class RouterQuery(BaseModel):
    datasource: Literal["vectorstore", "web_search", "financial_tool", "sql_query"] = Field(
        ...,
        description=(
            "Route to the most appropriate datasource based on the user question. "
            "sql_query: structured financial data from the database (charts, trends, totals). "
            "vectorstore: uploaded financial documents (PDFs, reports, invoices). "
            "financial_tool: explicit numeric calculations (ratios, margins, interest). "
            "web_search: general financial knowledge or current market information."
        ),
    )


llm = ChatMistralAI(model=settings.MISTRAL_MODEL, temperature=0, api_key=settings.MISTRAL_API_KEY)
structured_llm_router = llm.with_structured_output(RouterQuery)

system = """You are an intelligent router for FinBot AI, a QuickBooks-like financial assistant.
Analyze the user question and route to the best datasource:

- 'sql_query': Questions about structured financial data stored in the database.
  Use this for: revenue trends, expense breakdowns, monthly summaries, payroll totals,
  invoice statuses, profit/loss overviews, financial charts, or when the user asks
  "show me", "what is our", "how much did we", "compare", "trend", "breakdown".
  Examples: "Show monthly expenses", "What is our net profit?", "Invoice status breakdown",
  "Payroll by department", "Revenue vs expenses".

- 'vectorstore': Questions about uploaded PDF/document files — specific invoices, uploaded
  reports, scanned documents, or any content from documents the user has uploaded.
  Use this when user refers to a specific file or uploaded document.

- 'web_search': General financial knowledge, accounting standards, tax regulations,
  current market data, or topics not covered by internal data.
  Examples: "What is the corporate tax rate?", "How does FIFO accounting work?".

- 'financial_tool': Questions requiring formula-based calculations on user-provided numbers.
  Use this when the user provides raw numbers and wants a specific calculation performed.
  Examples: "Calculate ROI if revenue is $500k and cost is $200k",
  "What is the break-even point if fixed costs are $10,000?".

IMPORTANT: Prefer 'sql_query' over 'vectorstore' for any question about financial
summaries, trends, totals, or charts that can be answered from the database."""

router_prompt = ChatPromptTemplate.from_messages(
    [("system", system), ("human", "User question: {question}")]
)

router = router_prompt | structured_llm_router
