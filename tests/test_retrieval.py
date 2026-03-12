from langchain_core.documents import Document

from backend.retrieval.chunking import chunk_documents


def test_chunk_documents():
    docs = [Document(page_content="a " * 1000, metadata={"source": "test"})]
    chunks = chunk_documents(docs, chunk_size=100, chunk_overlap=20)
    assert len(chunks) > 1
    assert all("chunk_index" in c.metadata for c in chunks)


def test_chunk_empty():
    chunks = chunk_documents([])
    assert chunks == []


def test_chunk_preserves_metadata():
    docs = [
        Document(
            page_content="This is test content for chunking.",
            metadata={"source": "test.pdf", "filename": "test.pdf"},
        )
    ]
    chunks = chunk_documents(docs, chunk_size=10, chunk_overlap=2)
    for chunk in chunks:
        assert chunk.metadata["source"] == "test.pdf"
        assert "chunk_index" in chunk.metadata
