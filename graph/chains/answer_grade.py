from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableSequence

load_dotenv()

class GradeAnswer(BaseModel):
    """
    Binary score for answer to the user question.
    """
    binary_score: str = Field(description="Generated response is a anwer to the user question, 'yes' or 'no'.")

llm=ChatOpenAI(model="gpt-4-turbo",temperature=0)

structured_llm_grader=llm.with_structured_output(GradeAnswer)

system="""You are a grader assessing answer to the user question. \n 
    If the generated response resolves the user question, grade it as 'yes'. If it does not resolve the user question, grade it as 'no'. \n
    Give a binary score 'yes' or 'no' score to indicate whether the generated response is a answer to the user question."""

answer_prompt=ChatPromptTemplate.from_messages(
    [
        ("system",system),
        ("human", "Generated response: {generation}\n User question: {question}")
    ]
)

answer_grader:RunnableSequence=answer_prompt | structured_llm_grader