import logging

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

llm = ChatOpenAI(model=settings.OPENAI_MODEL, temperature=0)

calculator_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a financial calculator assistant. Given a financial question:\n"
            "1. Identify the required calculation (e.g., ROI, CAGR, P/E ratio, etc.)\n"
            "2. Extract the numbers from the question\n"
            "3. Perform the calculation step by step\n"
            "4. Present the result clearly with the formula used\n\n"
            "Common financial formulas:\n"
            "- ROI = (Net Profit / Cost of Investment) x 100\n"
            "- CAGR = (Ending Value / Beginning Value)^(1/n) - 1\n"
            "- P/E Ratio = Market Price per Share / Earnings per Share\n"
            "- Debt-to-Equity = Total Liabilities / Shareholders' Equity\n"
            "- Net Profit Margin = (Net Income / Revenue) x 100\n"
            "- Current Ratio = Current Assets / Current Liabilities",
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
