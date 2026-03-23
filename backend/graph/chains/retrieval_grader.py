from langchain_core.prompts import ChatPromptTemplate
from langchain_mistralai import ChatMistralAI
from pydantic import BaseModel, Field

from backend.config.settings import get_settings

settings = get_settings()


class GradeDocuments(BaseModel):
    binary_score: str = Field(
        description="Documents are relevant to the question, 'yes' or 'no'."
    )


llm = ChatMistralAI(model=settings.MISTRAL_MODEL, temperature=0, api_key=settings.MISTRAL_API_KEY)
structured_llm_grader = llm.with_structured_output(GradeDocuments)

system = (
    "You are a grader assessing relevance of a retrieved document to a user question.\n"
    "If the document contains keyword(s) or semantic meaning related to the question, "
    "grade it as relevant.\n"
    "Give a binary score 'yes' or 'no' to indicate whether the document is relevant."
)

grade_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", system),
        ("human", "Retrieved document: {document}\nUser question: {question}"),
    ]
)

retrieval_grader = grade_prompt | structured_llm_grader
