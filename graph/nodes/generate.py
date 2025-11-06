from graph.chains.generation import generation_chain
from graph.state import GraphState


def generate(state: GraphState):
    """
    Generates a response to the user question.

    Args:
    state(dict): The current graph state.

    Returns:
    state(dict): Updated graph state with generation.
    """
    print("...GENERATE...")
    question = state["question"]
    documents = state["documents"]
    context = "\n".join([doc.page_content for doc in documents]) if documents else ""
    generation = generation_chain.invoke({"question": question, "context": context})
    return {"generation": generation, "question": question, "documents": documents}