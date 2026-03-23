from typing import List, Optional

from langchain_core.documents import Document

from backend.retrieval.vectorstore import hybrid_search


def search_documents(
    query: str,
    top_k: int = 5,
    source_filter: Optional[str] = None,
    user_id: Optional[int] = None,
) -> List[Document]:
    clauses = []
    if user_id is not None:
        clauses.append({"user_id": {"$eq": float(user_id)}})
    if source_filter:
        clauses.append({"source": {"$eq": source_filter}})
    if not clauses:
        filter_dict = None
    elif len(clauses) == 1:
        filter_dict = clauses[0]
    else:
        filter_dict = {"$and": clauses}
    return hybrid_search(query=query, top_k=top_k, filter_dict=filter_dict)
