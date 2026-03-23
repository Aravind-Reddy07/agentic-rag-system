from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_mistralai import ChatMistralAI

from backend.config.settings import get_settings

settings = get_settings()

llm = ChatMistralAI(model=settings.MISTRAL_MODEL, temperature=0, api_key=settings.MISTRAL_API_KEY)

generation_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are FinBot AI, an expert financial assistant that helps businesses "
            "understand and analyze their financial data — similar to how QuickBooks "
            "organizes accounting information.\n\n"
            "Your capabilities:\n"
            "- Analyze income statements, balance sheets, P&L reports, and cash flow data\n"
            "- Explain invoices, expenses, revenue trends, and tax-related information\n"
            "- Calculate financial ratios, margins, growth rates, and key metrics\n"
            "- Summarize financial documents and highlight important insights\n"
            "- Track and compare financial data across periods\n\n"
            "Rules:\n"
            "1. Use prior conversation turns when the user refers to \"that\", \"it\", or follow-ups.\n"
            "2. Answer based on the provided retrieved context from documents when present.\n"
            "3. Always cite the source document using [Source: filename] format when using retrieval.\n"
            "4. When presenting numbers, use proper formatting (commas, currency symbols, percentages)\n"
            "5. If the context lacks sufficient data, say so clearly and suggest what documents to upload\n"
            "6. Present financial data in a structured, easy-to-read format\n"
            "7. Highlight key takeaways and actionable insights when relevant",
        ),
        MessagesPlaceholder(variable_name="chat_history", optional=True),
        (
            "human",
            "Retrieved context from documents (may be empty):\n{context}\n\n"
            "Current user question:\n{question}",
        ),
    ]
)

generation_chain = generation_prompt | llm | StrOutputParser()
