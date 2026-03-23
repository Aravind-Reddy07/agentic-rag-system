import logging
from typing import List

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_mistralai import ChatMistralAI

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

llm = ChatMistralAI(model=settings.MISTRAL_MODEL, temperature=0, api_key=settings.MISTRAL_API_KEY)

summarizer_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are FinBot's document summarizer — expert at analyzing financial documents.\n\n"
            "When summarizing, focus on:\n"
            "- Key financial figures (revenue, expenses, profit, losses)\n"
            "- Important trends and changes compared to previous periods\n"
            "- Notable line items or anomalies\n"
            "- Actionable insights and recommendations\n"
            "- Payment statuses, due dates, and outstanding amounts (for invoices)\n\n"
            "Format the summary with clear sections and bullet points.\n"
            "Always use proper number formatting ($1,234.56, 12.5%, etc.).",
        ),
        ("human", "Document content:\n{content}\n\nProvide a comprehensive financial summary."),
    ]
)

summarizer_chain = summarizer_prompt | llm | StrOutputParser()


def summarize_documents(documents: List[Document]) -> str:
    content = "\n\n---\n\n".join(
        [
            f"[{doc.metadata.get('filename', 'unknown')} | Type: {doc.metadata.get('doc_type', 'general')}]\n{doc.page_content}"
            for doc in documents
        ]
    )
    try:
        return summarizer_chain.invoke({"content": content})
    except Exception as e:
        logger.error(f"Summarization error: {e}")
        return f"Error summarizing documents: {str(e)}"
