from graph.chains.retrieval_grader import retrieval_grader, GradeDocuments
from graph.state import GraphState
from dotenv import load_dotenv
from typing import List
from graph.nodes.retrieve import retrieve

load_dotenv()

def grade_documents(state: GraphState):
    """
    Determines whether the retrieved documents are relevant to the user question
    If any document is not relevant, we will set a flag to run web search.

    Args:
    state(dict): The current graph state.

    Returns:
    state(dict): Filtered out irrelevant documents and updated web_search state.
    """
    print("...CHECK DOCUMENT RELEVANCE TO THE QUESTION...")
    documents = state["documents"]
    question = state["question"]
    web_search = False
    filtered_docs=[]
    for doc in documents:
        score = retrieval_grader.invoke({"document": doc.page_content, "question": question})
        if score.binary_score.lower() == "yes":
            print("GRADE: DOCUMENT IS RELEVANT")
            filtered_docs.append(doc)
        else:
            print("GRADE: DOCUMENT IS NOT RELEVANT, SETTING WEB SEARCH FLAG")
            web_search = True
            continue

    return {"documents": filtered_docs, "web_search":web_search, "question": question}