from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableSequence
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from backend.config.settings import get_settings

settings = get_settings()


class GradeAnswer(BaseModel):
    binary_score: str = Field(
        description="Answer addresses the question, 'yes' or 'no'."
    )


llm = ChatOpenAI(model=settings.OPENAI_MODEL, temperature=0)
structured_llm_grader = llm.with_structured_output(GradeAnswer)

system = (
    "You are a grader assessing whether an answer addresses a user question.\n"
    "Give a binary score 'yes' or 'no'. "
    "'yes' means the answer resolves the question."
)

answer_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", system),
        ("human", "Answer: {generation}\n\nQuestion: {question}"),
    ]
)

answer_grader: RunnableSequence = answer_prompt | structured_llm_grader
