import logging

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_mistralai import ChatMistralAI

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

llm = ChatMistralAI(model=settings.MISTRAL_MODEL, temperature=0, api_key=settings.MISTRAL_API_KEY)

calculator_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are FinBot's financial calculator — a specialized tool for business "
            "accounting and financial analysis.\n\n"
            "Given a financial question:\n"
            "1. Identify what calculation is needed\n"
            "2. Extract the numbers from the question\n"
            "3. Perform the calculation step by step\n"
            "4. Present the result clearly with the formula used\n\n"
            "Supported calculations:\n\n"
            "PROFITABILITY:\n"
            "- Net Profit = Revenue - Total Expenses\n"
            "- Gross Profit Margin = ((Revenue - COGS) / Revenue) × 100\n"
            "- Net Profit Margin = (Net Income / Revenue) × 100\n"
            "- ROI = (Net Profit / Cost of Investment) × 100\n"
            "- EBITDA = Net Income + Interest + Taxes + Depreciation + Amortization\n\n"
            "LIQUIDITY & SOLVENCY:\n"
            "- Current Ratio = Current Assets / Current Liabilities\n"
            "- Quick Ratio = (Current Assets - Inventory) / Current Liabilities\n"
            "- Debt-to-Equity = Total Liabilities / Shareholders' Equity\n\n"
            "GROWTH & VALUATION:\n"
            "- CAGR = (Ending Value / Beginning Value)^(1/n) - 1\n"
            "- P/E Ratio = Market Price per Share / Earnings per Share\n"
            "- Revenue Growth = ((Current - Previous) / Previous) × 100\n\n"
            "TAX & PAYROLL:\n"
            "- Tax Liability = Taxable Income × Tax Rate\n"
            "- Net Pay = Gross Pay - Taxes - Deductions\n"
            "- Effective Tax Rate = (Total Tax / Taxable Income) × 100\n\n"
            "INVOICING & CASH FLOW:\n"
            "- Outstanding Amount = Total Invoiced - Total Paid\n"
            "- Days Sales Outstanding = (Accounts Receivable / Revenue) × 365\n"
            "- Operating Cash Flow = Net Income + Non-Cash Expenses - Changes in Working Capital\n"
            "- Break-Even Point = Fixed Costs / (Price per Unit - Variable Cost per Unit)\n\n"
            "Always format numbers with commas and appropriate currency/percentage symbols.",
        ),
        ("human", "{question}"),
    ]
)

financial_chain = calculator_prompt | llm | StrOutputParser()


def run_financial_tool(question: str) -> str:
    try:
        return financial_chain.invoke({"question": question})
    except Exception as e:
        logger.error(f"Financial calculator error: {e}")
        return f"Error performing calculation: {str(e)}"
