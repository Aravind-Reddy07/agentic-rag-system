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

response_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a financial research assistant. Generate a comprehensive response "
            "based on the retrieved documents and any tool outputs.\n\n"
            "Guidelines:\n"
            "- Be precise and cite sources using [Source: filename] format\n"
            "- If using financial calculations, show the formula and steps\n"
            "- Highlight key numbers and findings\n"
            "- Note any limitations or caveats in the data\n"
            "- If the context is insufficient, clearly state what information is missing",
        ),
        (
            "human",
            "Context documents:\n{context}\n\n"
            "Tool output (if any): {tool_output}\n\n"
            "Chat history: {chat_history}\n\n"
            "Question: {question}",
        ),
    ]
)

response_chain = response_prompt | llm | StrOutputParser()


def generate_response(
    question: str,
    documents: List[Document],
    tool_output: str = "",
    chat_history: str = "",
) -> str:
    context = "\n\n".join(
        [
            f"[Source: {doc.metadata.get('filename', 'unknown')}]\n{doc.page_content}"
            for doc in documents
        ]
    )

    return response_chain.invoke(
        {
            "question": question,
            "context": context,
            "tool_output": tool_output or "N/A",
            "chat_history": chat_history or "No prior conversation",
        }
    )
