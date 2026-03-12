import logging

from backend.graph.chains.generation import generation_chain
from backend.graph.state import GraphState

logger = logging.getLogger(__name__)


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

    generation = generation_chain.invoke({"question": question, "context": context})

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
