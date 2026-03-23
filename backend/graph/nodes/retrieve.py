import logging

from backend.graph.state import GraphState
from backend.retrieval.vectorstore import query_vectors

logger = logging.getLogger(__name__)


def retrieve(state: GraphState) -> dict:
    logger.info("Retrieving documents from vector store")
    q = state["question"]
    ctx = (state.get("conversation_context") or "").strip()
    rq = f"{ctx}\n\nCurrent question: {q}" if ctx else q
    uid = state.get("user_id")
    filter_dict = None
    if uid is not None:
        filter_dict = {"user_id": {"$eq": float(uid)}}
    documents = query_vectors(rq, filter_dict=filter_dict)
    return {"documents": documents, "question": q}
