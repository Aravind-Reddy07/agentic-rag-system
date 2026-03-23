import logging

from backend.graph.chains.retrieval_grader import retrieval_grader
from backend.graph.state import GraphState

logger = logging.getLogger(__name__)


def grade_documents(state: GraphState) -> dict:
    logger.info("Grading document relevance")
    documents = state["documents"]
    q = state["question"]
    ctx = (state.get("conversation_context") or "").strip()
    grading_q = f"{ctx}\n\nLatest question: {q}" if ctx else q
    web_search = False
    filtered_docs = []

    for doc in documents:
        score = retrieval_grader.invoke(
            {"document": doc.page_content, "question": grading_q}
        )
        if score.binary_score.lower() == "yes":
            filtered_docs.append(doc)
        else:
            web_search = True

    return {"documents": filtered_docs, "web_search": web_search, "question": q}
