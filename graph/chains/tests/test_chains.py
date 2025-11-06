from pprint import pprint
from ingestion import retriever
from graph.chains.retrieval_grader import retrieval_grader, GradeDocuments
from graph.chains.generation import generation_chain
from graph.chains.hallucination_grader import hallucination_grader, GradeHallucination
from graph.chains.router import router, RouterQuery

def test_retrieve_grade_yes()->None:
    question = "agent memory"
    docs = retriever.invoke(question)
    doc_txt = docs[1].page_content
    res: GradeDocuments = retrieval_grader.invoke({"document": doc_txt, "question": question})
    assert res.binary_score == "yes"

def test_retrieve_grade_no()->None:
    question = "agent memory"
    docs = retriever.invoke(question)
    doc_txt = docs[1].page_content
    res: GradeDocuments = retrieval_grader.invoke({"document": doc_txt, "question": "how to make pizza?"})
    assert res.binary_score == "no"

def test_generation()->None:
    question = "agent memory"
    docs = retriever.invoke(question)
    generation = generation_chain.invoke({"question": question, "context": docs})
    pprint(generation)

def test_hallucination_grader_answer_yes()->None:
    question = "agent memory"
    docs = retriever.invoke(question)
    generation = generation_chain.invoke({"question": question, "context": docs})
    res: GradeHallucination = hallucination_grader.invoke({"generation": generation, "documents": docs})
    assert res.binary_score == "yes"

def test_hallucination_grader_answer_no()->None:
    question = "agent memory"
    docs = retriever.invoke(question)
    generation = generation_chain.invoke({"question": question, "context": docs})
    res: GradeHallucination = hallucination_grader.invoke({"generation": "The capital of France is Paris.", "documents": docs})
    assert res.binary_score == "no"

def test_router_vectorstore()->None:
    question = "agent memory"
    res: RouterQuery = router.invoke({"question": question})
    assert res.datasource == "vectorstore"

def test_router_web_search()->None:
    question = "how to make pizza?"
    res: RouterQuery = router.invoke({"question": question})
    assert res.datasource == "web_search"
