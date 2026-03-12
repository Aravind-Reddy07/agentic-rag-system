import logging

from backend.graph.state import GraphState
from backend.retrieval.vectorstore import query_vectors

logger = logging.getLogger(__name__)


def retrieve(state: GraphState) -> dict:
    logger.info("Retrieving documents from vector store")
    question = state["question"]
    documents = query_vectors(question)
    return {"documents": documents, "question": question}
