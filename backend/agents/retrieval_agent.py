import logging
from typing import List, Optional

from langchain_core.documents import Document

from backend.retrieval.vectorstore import query_vectors, hybrid_search

logger = logging.getLogger(__name__)


def retrieve_with_context(
    question: str,
    top_k: int = 5,
    source_filter: Optional[str] = None,
) -> List[Document]:
    """Retrieve documents with optional source filtering and re-ranking."""
    filter_dict = {"source": source_filter} if source_filter else None

    docs = hybrid_search(
        query=question,
        top_k=top_k,
        filter_dict=filter_dict,
    )

    docs.sort(key=lambda d: d.metadata.get("score", 0), reverse=True)

    logger.info(f"Retrieved {len(docs)} documents for: {question[:80]}...")
    return docs
