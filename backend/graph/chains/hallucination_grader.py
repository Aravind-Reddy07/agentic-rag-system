from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableSequence
from langchain_mistralai import ChatMistralAI
from pydantic import BaseModel, Field

from backend.config.settings import get_settings

settings = get_settings()


class GradeHallucination(BaseModel):
    binary_score: str = Field(
        description="Answer is grounded in the documents, 'yes' or 'no'."
    )


llm = ChatMistralAI(model=settings.MISTRAL_MODEL, temperature=0, api_key=settings.MISTRAL_API_KEY)
structured_llm_grader = llm.with_structured_output(GradeHallucination)

system = (
    "You are a grader assessing whether an LLM generation is grounded in "
    "a set of retrieved documents.\n"
    "Give a binary score 'yes' or 'no'. "
    "'yes' means the generation is supported by the documents."
)

hallucination_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", system),
        ("human", "Documents: {documents}\n\nGeneration: {generation}"),
    ]
)

hallucination_grader: RunnableSequence = hallucination_prompt | structured_llm_grader
