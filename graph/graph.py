from langgraph.graph import StateGraph, END, START
from graph.state import GraphState
from graph.nodes.retrieve import retrieve
from graph.nodes.grade_documents import grade_documents
from graph.nodes.websearch import web_search
from graph.nodes.generate import generate
from graph.chains.hallucination_grader import hallucination_grader
from graph.chains.answer_grade import answer_grader 
from graph.chains.router import router, RouterQuery

graph = StateGraph(state_schema=GraphState)

RETRIEVE="retrieve"
GRADE="grade"
WEB_SEARCH="web_search"
GENERATE="generate"

def next_node(state: GraphState):
    if state["web_search"]:
        return WEB_SEARCH
    else:
        return GENERATE

def generated_response_grounded_and_answers_question(state: GraphState):
    generation = state["generation"]
    question = state["question"]
    documents = state["documents"]
    hallucination_score = hallucination_grader.invoke({"generation": generation, "documents": documents})
    if hallucination_score.binary_score.lower() == "yes":
        print("...GRADE: GENERATED RESPONSE IS GROUNDED...")
        answer_score = answer_grader.invoke({"generation": generation, "question": question})
        if answer_score.binary_score.lower() == "yes":
            print("...GRADE: GENERATED RESPONSE ANSWERS THE QUESTION...")
            return "useful"
        else:
            print("...GRADE: GENERATED RESPONSE DOES NOT ANSWER THE QUESTION, GOING BACK TO WEB SEARCH...")
            return "not useful"
    else:
        print("...GRADE: GENERATED RESPONSE IS NOT GROUNDED, GOING BACK TO WEB SEARCH...")
        return "not supported"

def decide_datasource(state: GraphState):
    question = state["question"]
    res: RouterQuery = router.invoke({"question": question})
    if res.datasource == "vectorstore":
        print("ROUTER: ROUTING TO VECTORSTORE")
        return RETRIEVE
    elif res.datasource == "web_search":
        print("ROUTER: ROUTING TO WEB SEARCH")
        return WEB_SEARCH

graph.add_node(RETRIEVE,retrieve)
graph.add_node(GRADE,grade_documents)
graph.add_node(WEB_SEARCH,web_search)
graph.add_node(GENERATE,generate)

graph.set_conditional_entry_point(decide_datasource,{RETRIEVE:RETRIEVE,WEB_SEARCH:WEB_SEARCH})
graph.add_edge(RETRIEVE,GRADE)
graph.add_conditional_edges(GRADE,next_node,{WEB_SEARCH:WEB_SEARCH,GENERATE:GENERATE})
graph.add_edge(WEB_SEARCH,GENERATE)

graph.add_conditional_edges(GENERATE,generated_response_grounded_and_answers_question,{"useful":END,"not useful":WEB_SEARCH,"not supported":GENERATE})

graph.add_edge(GENERATE,END)

app = graph.compile()