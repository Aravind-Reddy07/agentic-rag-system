import logging

from langgraph.graph import END, StateGraph

from backend.graph.chains.answer_grader import answer_grader
from backend.graph.chains.hallucination_grader import hallucination_grader
from backend.graph.chains.router import RouterQuery, router
from backend.graph.nodes.generate import generate
from backend.graph.nodes.grade_documents import grade_documents
from backend.graph.nodes.retrieve import retrieve
from backend.graph.nodes.sql_query import sql_query
from backend.graph.nodes.web_search import web_search
from backend.graph.state import GraphState
from backend.tools.financial_calculator import run_financial_tool

logger = logging.getLogger(__name__)

RETRIEVE = "retrieve"
GRADE = "grade"
WEB_SEARCH = "web_search"
GENERATE = "generate"
TOOL_EXECUTE = "tool_execute"
SQL_QUERY = "sql_query"
MAX_RETRIES = 3


def _router_question(state: GraphState) -> str:
    q = state["question"]
    ctx = (state.get("conversation_context") or "").strip()
    if ctx:
        return f"Conversation so far:\n{ctx}\n\nCurrent user message: {q}"
    return q


def route_question(state: GraphState) -> str:
    result: RouterQuery = router.invoke({"question": _router_question(state)})
    logger.info(f"Router decision: {result.datasource}")
    if result.datasource == "vectorstore":
        return RETRIEVE
    elif result.datasource == "financial_tool":
        return TOOL_EXECUTE
    elif result.datasource == "sql_query":
        return SQL_QUERY
    return WEB_SEARCH


def decide_after_grading(state: GraphState) -> str:
    if state["web_search"]:
        return WEB_SEARCH
    return GENERATE


def _grading_question(state: GraphState) -> str:
    q = state["question"]
    ctx = (state.get("conversation_context") or "").strip()
    if ctx:
        return f"{ctx}\n\nLatest user message: {q}"
    return q


def check_generation_quality(state: GraphState) -> str:
    generation = state["generation"]
    question = _grading_question(state)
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
    ctx = (state.get("conversation_context") or "").strip()
    q = state["question"]
    tool_input = f"{ctx}\n\nCurrent: {q}" if ctx else q
    result = run_financial_tool(tool_input)
    return {
        "generation": result,
        "question": q,
        "documents": state.get("documents", []),
        "citations": [],
        "tool_output": result,
        "sql_result": None,
        "chart_data": None,
    }


def build_graph() -> StateGraph:
    graph = StateGraph(state_schema=GraphState)

    graph.add_node(RETRIEVE, retrieve)
    graph.add_node(GRADE, grade_documents)
    graph.add_node(WEB_SEARCH, web_search)
    graph.add_node(GENERATE, generate)
    graph.add_node(TOOL_EXECUTE, tool_execute)
    graph.add_node(SQL_QUERY, sql_query)

    graph.set_conditional_entry_point(
        route_question,
        {
            RETRIEVE: RETRIEVE,
            WEB_SEARCH: WEB_SEARCH,
            TOOL_EXECUTE: TOOL_EXECUTE,
            SQL_QUERY: SQL_QUERY,
        },
    )

    graph.add_edge(RETRIEVE, GRADE)
    graph.add_conditional_edges(
        GRADE, decide_after_grading, {WEB_SEARCH: WEB_SEARCH, GENERATE: GENERATE}
    )
    graph.add_edge(WEB_SEARCH, GENERATE)
    graph.add_edge(TOOL_EXECUTE, END)
    graph.add_edge(SQL_QUERY, END)
    graph.add_conditional_edges(
        GENERATE,
        check_generation_quality,
        {"useful": END, "not useful": WEB_SEARCH, "not supported": GENERATE},
    )

    return graph


rag_app = build_graph().compile()
