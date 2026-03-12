import logging
from typing import List

from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

llm = ChatOpenAI(model=settings.OPENAI_MODEL, temperature=0)

summarizer_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a document summarization expert. Provide a concise, "
            "well-structured summary of the following document content.\n"
            "Focus on key findings, important data points, and actionable insights.",
        ),
        ("human", "Document content:\n{content}\n\nProvide a comprehensive summary."),
    ]
)

summarizer_chain = summarizer_prompt | llm | StrOutputParser()


def summarize_documents(documents: List[Document]) -> str:
    content = "\n\n---\n\n".join(
        [
            f"[{doc.metadata.get('filename', 'unknown')}]\n{doc.page_content}"
            for doc in documents
        ]
    )
    try:
        return summarizer_chain.invoke({"content": content})
    except Exception as e:
        logger.error(f"Summarization error: {e}")
        return f"Error summarizing documents: {str(e)}"
