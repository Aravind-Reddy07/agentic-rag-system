import logging

from langchain_core.messages import AIMessage, HumanMessage

from backend.config.settings import get_settings
from backend.graph.chains.generation import generation_chain
from backend.graph.state import GraphState

logger = logging.getLogger(__name__)
settings = get_settings()


def _history_to_messages(history: list) -> list:
    limit = settings.CHAT_GENERATION_HISTORY_MESSAGES
    msgs = []
    for h in (history or [])[-limit:]:
        role = h.get("role")
        content = (h.get("content") or "").strip()
        if not content:
            continue
        if role == "user":
            msgs.append(HumanMessage(content=content))
        elif role == "assistant":
            msgs.append(AIMessage(content=content))
    return msgs


def generate(state: GraphState) -> dict:
    retry_count = state.get("retry_count", 0)
    logger.info(f"Generating response (attempt {retry_count + 1})")
    question = state["question"]
    documents = state["documents"]

    context = (
        "\n\n".join(
            [
                f"[Source: {doc.metadata.get('filename', 'unknown')}]\n{doc.page_content}"
                for doc in documents
            ]
        )
        if documents
        else ""
    )

    chat_history = _history_to_messages(state.get("chat_history") or [])

    generation = generation_chain.invoke(
        {
            "chat_history": chat_history,
            "question": question,
            "context": context,
        }
    )

    citations = []
    if documents:
        seen_sources = set()
        for doc in documents:
            source = doc.metadata.get("source", "unknown")
            if source not in seen_sources:
                citations.append(
                    {
                        "source": source,
                        "filename": doc.metadata.get("filename", "unknown"),
                        "score": doc.metadata.get("score", 0),
                    }
                )
                seen_sources.add(source)

    return {
        "generation": generation,
        "question": question,
        "documents": documents,
        "citations": citations,
        "retry_count": retry_count + 1,
    }
