from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from backend.config.settings import get_settings

settings = get_settings()


class RouterQuery(BaseModel):
    datasource: Literal["vectorstore", "web_search", "financial_tool"] = Field(
        ...,
        description=(
            "Route to vectorstore for document retrieval, "
            "web_search for general queries, "
            "or financial_tool for calculations."
        ),
    )


llm = ChatOpenAI(model=settings.OPENAI_MODEL, temperature=0)
structured_llm_router = llm.with_structured_output(RouterQuery)

system = """You are an intelligent router for a financial RAG system.
Analyze the user question and route to the best datasource:
- 'vectorstore': Questions about uploaded documents, financial reports, company data, or domain-specific knowledge.
- 'web_search': General knowledge questions or current events not in the document store.
- 'financial_tool': Questions requiring calculations like ratios, returns, comparisons, or numeric analysis."""

router_prompt = ChatPromptTemplate.from_messages(
    [("system", system), ("human", "User question: {question}")]
)

router = router_prompt | structured_llm_router
