from typing import List, NotRequired, Optional, TypedDict

from langchain_core.documents import Document


class GraphState(TypedDict):
    question: str
    generation: str
    web_search: bool
    documents: List[Document]
    citations: List[dict]
    chat_history: List[dict]
    """Prior turns loaded from DB (excludes current user message)."""
    conversation_context: str
    """Formatted transcript for router / retriever / SQL follow-ups."""
    user_id: NotRequired[int]
    """Authenticated user — Pinecone filter for RAG isolation."""
    company_ids: NotRequired[List[int]]
    """Companies this user may query (SQL + document uploads)."""
    session_id: Optional[str]
    intent: Optional[str]
    tool_output: Optional[str]
    retry_count: int
    # SQL / chart extensions
    sql_result: Optional[str]   # JSON string of raw query data
    chart_data: Optional[str]   # JSON string of Plotly chart spec
    generated_sql: NotRequired[Optional[str]]  # LLM-generated SELECT when SQL agent runs
