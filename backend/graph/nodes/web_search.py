import logging

from langchain_core.documents import Document
from langchain_tavily import TavilySearch

from backend.graph.state import GraphState

logger = logging.getLogger(__name__)

web_search_tool = TavilySearch(max_results=3)


def web_search(state: GraphState) -> dict:
    logger.info("Performing web search")
    question = state["question"]
    documents = state.get("documents", []) or []

    results = web_search_tool.invoke(question)
    if isinstance(results, list):
        joined = "\n".join(str(r) for r in results)
    else:
        joined = str(results)

    web_doc = Document(
        page_content=joined,
        metadata={"source": "web_search", "filename": "web_search"},
    )
    documents.append(web_doc)

    return {"documents": documents, "question": question}
