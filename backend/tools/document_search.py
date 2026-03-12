from typing import List, Optional

from langchain_core.documents import Document

from backend.retrieval.vectorstore import hybrid_search


def search_documents(
    query: str,
    top_k: int = 5,
    source_filter: Optional[str] = None,
) -> List[Document]:
    filter_dict = None
    if source_filter:
        filter_dict = {"source": source_filter}
    return hybrid_search(query=query, top_k=top_k, filter_dict=filter_dict)
