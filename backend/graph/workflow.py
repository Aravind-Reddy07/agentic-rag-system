import logging

from langgraph.graph import END, StateGraph

from backend.graph.chains.answer_grader import answer_grader
from backend.graph.chains.hallucination_grader import hallucination_grader
from backend.graph.chains.router import RouterQuery, router
from backend.graph.nodes.generate import generate
from backend.graph.nodes.grade_documents import grade_documents
from backend.graph.nodes.retrieve import retrieve
from backend.graph.nodes.web_search import web_search
from backend.graph.state import GraphState
from backend.tools.financial_calculator import run_financial_tool

logger = logging.getLogger(__name__)

RETRIEVE = "retrieve"
GRADE = "grade"
WEB_SEARCH = "web_search"
GENERATE = "generate"
TOOL_EXECUTE = "tool_execute"
MAX_RETRIES = 3


def route_question(state: GraphState) -> str:
    question = state["question"]
    result: RouterQuery = router.invoke({"question": question})
    logger.info(f"Router decision: {result.datasource}")
    if result.datasource == "vectorstore":
        return RETRIEVE
    elif result.datasource == "financial_tool":
        return TOOL_EXECUTE
    return WEB_SEARCH


def decide_after_grading(state: GraphState) -> str:
    if state["web_search"]:
        return WEB_SEARCH
    return GENERATE


def check_generation_quality(state: GraphState) -> str:
    generation = state["generation"]
    question = state["question"]
    documents = state["documents"]
    retry_count = state.get("retry_count", 0)

    if retry_count >= MAX_RETRIES:
        logger.warning(f"Max retries ({MAX_RETRIES}) reached, returning current generation")
        return "useful"

    formatted_docs = "\n\n".join(doc.page_content for doc in documents) if documents else ""
    hallucination_score = hallucination_grader.invoke(
        {"generation": generation, "documents": formatted_docs}
    )
    if hallucination_score.binary_score.lower() == "yes":
        answer_score = answer_grader.invoke(
            {"generation": generation, "question": question}
        )
        if answer_score.binary_score.lower() == "yes":
            return "useful"
        return "not useful"
    return "not supported"


def tool_execute(state: GraphState) -> dict:
    question = state["question"]
    result = run_financial_tool(question)
    return {
        "generation": result,
        "question": question,
        "documents": state.get("documents", []),
        "citations": [],
        "tool_output": result,
    }


def build_graph() -> StateGraph:
    graph = StateGraph(state_schema=GraphState)

    graph.add_node(RETRIEVE, retrieve)
    graph.add_node(GRADE, grade_documents)
    graph.add_node(WEB_SEARCH, web_search)
    graph.add_node(GENERATE, generate)
    graph.add_node(TOOL_EXECUTE, tool_execute)

    graph.set_conditional_entry_point(
        route_question,
        {RETRIEVE: RETRIEVE, WEB_SEARCH: WEB_SEARCH, TOOL_EXECUTE: TOOL_EXECUTE},
    )

    graph.add_edge(RETRIEVE, GRADE)
    graph.add_conditional_edges(
        GRADE, decide_after_grading, {WEB_SEARCH: WEB_SEARCH, GENERATE: GENERATE}
    )
    graph.add_edge(WEB_SEARCH, GENERATE)
    graph.add_edge(TOOL_EXECUTE, END)
    graph.add_conditional_edges(
        GENERATE,
        check_generation_quality,
        {"useful": END, "not useful": WEB_SEARCH, "not supported": GENERATE},
    )

    return graph


rag_app = build_graph().compile()
