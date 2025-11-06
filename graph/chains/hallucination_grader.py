from langchain import hub
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableSequence

load_dotenv()

class GradeHallucination(BaseModel):
    """
    Binary score for hallucination check on generated response.
    """
    binary_score: str = Field(description="Generated response contains information that is not supported by the retrieved documents, 'yes' or 'no'.")

llm=ChatOpenAI(model="gpt-4-turbo",temperature=0)

structured_llm_grader=llm.with_structured_output(GradeHallucination)

system="""You are a grader assessing hallucination of a generated response. \n 
    If the generated response contains information that is not supported by the retrieved documents, grade it as hallucinated.\n
    If the retrieved documents are empty, grade it as not hallucinated.\n
    Give a binary score 'yes' or 'no' score to indicate whether the generated response is supported by the retrieved documents."""

hallucination_prompt=ChatPromptTemplate.from_messages(
    [
        ("system",system),
        ("human", "Generated response: {generation}\n Retrieved documents: {documents}")
    ]
)

hallucination_grader:RunnableSequence=hallucination_prompt | structured_llm_grader