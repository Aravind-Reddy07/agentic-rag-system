from graph.state import GraphState
from langchain_tavily import TavilySearch
from dotenv import load_dotenv
from typing import List
from langchain_core.documents import Document

load_dotenv()

web_search_tool=TavilySearch(max_results=3)


def web_search(state: GraphState):
    """
    Performs web search for additional information if the retrieved documents are not relevant to the user question.

    Args:
    state(dict): The current graph state.

    Returns:
    state(dict): Updated graph state with web search results.
    """
    print("...PERFORMING WEB SEARCH...")
    question = state["question"]
    documents = state.get("documents", [])
    
    tavily_results = web_search_tool.invoke(question)
    joined_tavily_results = "\n".join([result for result in tavily_results])

    web_results = Document(page_content=joined_tavily_results)

    if documents is not None:
        documents.append(web_results)
    else:
        documents = [web_results]
    
    return {"documents": documents, "question": question}

if __name__ == "__main__":
    result=web_search({"question":"agent memory","documents":None})
    print(result)
