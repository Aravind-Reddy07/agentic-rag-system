from typing import List, Optional, TypedDict

from langchain_core.documents import Document


class GraphState(TypedDict):
    question: str
    generation: str
    web_search: bool
    documents: List[Document]
    citations: List[dict]
    chat_history: List[dict]
    session_id: Optional[str]
    intent: Optional[str]
    tool_output: Optional[str]
    retry_count: int
