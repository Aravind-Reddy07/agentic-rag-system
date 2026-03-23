import logging

from langchain_core.documents import Document
from langchain_tavily import TavilySearch

from backend.config.settings import get_settings
from backend.graph.state import GraphState

logger = logging.getLogger(__name__)
settings = get_settings()

web_search_tool = TavilySearch(max_results=3, tavily_api_key=settings.TAVILY_API_KEY)


def web_search(state: GraphState) -> dict:
    logger.info("Performing web search")
    q = state["question"]
    ctx = (state.get("conversation_context") or "").strip()
    search_q = f"{ctx}\n\nCurrent question: {q}" if ctx else q
    documents = state.get("documents", []) or []

    results = web_search_tool.invoke(search_q)
    if isinstance(results, list):
        joined = "\n".join(str(r) for r in results)
    else:
        joined = str(results)

    web_doc = Document(
        page_content=joined,
        metadata={"source": "web_search", "filename": "web_search"},
    )
    documents.append(web_doc)

    return {"documents": documents, "question": q}
