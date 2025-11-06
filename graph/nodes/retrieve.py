from dotenv import load_dotenv
from ingestion import retriever
from graph.state import GraphState

load_dotenv()

def retrieve(state: GraphState):
    """
    Retrieve documents from the vector store.
    """
    print("...RETRIEVE...")
    question = state["question"]
    documents = retriever.invoke(question)
    return {"documents": documents, "question": question}

