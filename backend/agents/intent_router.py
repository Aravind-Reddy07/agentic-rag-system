import logging
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_mistralai import ChatMistralAI
from pydantic import BaseModel, Field

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class IntentClassification(BaseModel):
    intent: Literal[
        "document_query",
        "financial_calculation",
        "document_summary",
        "general_question",
    ] = Field(
        ...,
        description="The classified intent of the user query.",
    )
    confidence: float = Field(
        ...,
        description="Confidence score between 0 and 1.",
        ge=0.0,
        le=1.0,
    )


llm = ChatMistralAI(model=settings.MISTRAL_MODEL, temperature=0, api_key=settings.MISTRAL_API_KEY)
structured_llm = llm.with_structured_output(IntentClassification)

intent_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an intent classifier for a financial RAG system.\n"
            "Classify user queries into one of these intents:\n"
            "- 'document_query': Questions about uploaded documents or financial reports\n"
            "- 'financial_calculation': Questions requiring financial calculations\n"
            "- 'document_summary': Requests to summarize documents\n"
            "- 'general_question': General questions not specific to documents\n\n"
            "Also provide a confidence score between 0 and 1.",
        ),
        ("human", "{question}"),
    ]
)

intent_classifier = intent_prompt | structured_llm


def classify_intent(question: str) -> IntentClassification:
    result = intent_classifier.invoke({"question": question})
    logger.info(f"Intent: {result.intent} (confidence: {result.confidence:.2f})")
    return result
