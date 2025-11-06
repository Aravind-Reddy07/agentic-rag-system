from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
from typing import Literal


load_dotenv()

class RouterQuery(BaseModel):
    """
    Router query to the best datasource to answer a user question.
    """
    datasource: Literal["web_search", "vectorstore"] = Field(..., description="Given a user question choose to route it to web search or vectorstore.")


llm=ChatOpenAI(model="gpt-4-turbo",temperature=0)

structured_llm_router=llm.with_structured_output(RouterQuery)

system="""You are a router assessing the best datasource to answer a user question. \n 
    If the user question is about agents, prompt engineering, and adversarial attacks, route it to the 'vectorstore'. 
    Otherwise, route it to the 'web_search'."""

router_prompt=ChatPromptTemplate.from_messages(
    [
        ("system",system),
        ("human", "User question: {question}")
    ]
)

router=router_prompt | structured_llm_router