import logging
from typing import List, Dict, Any, Optional

from langchain_core.documents import Document
from pinecone import Pinecone, ServerlessSpec

from backend.config.settings import get_settings
from backend.retrieval.embeddings import embed_texts, embed_query

logger = logging.getLogger(__name__)
settings = get_settings()

_index = None


def get_pinecone_index():
    global _index
    if _index is None:
        pc = Pinecone(api_key=settings.PINECONE_API_KEY)
        existing = [idx.name for idx in pc.list_indexes()]
        if settings.PINECONE_INDEX_NAME not in existing:
            pc.create_index(
                name=settings.PINECONE_INDEX_NAME,
                dimension=settings.EMBEDDING_DIMENSIONS,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud=settings.PINECONE_CLOUD,
                    region=settings.PINECONE_REGION,
                ),
            )
        _index = pc.Index(settings.PINECONE_INDEX_NAME)
    return _index


def upsert_documents(documents: List[Document], namespace: str = "") -> int:
    if not documents:
        return 0

    index = get_pinecone_index()
    texts = [doc.page_content for doc in documents]
    embeddings = embed_texts(texts)

    vectors = []
    for i, (doc, embedding) in enumerate(zip(documents, embeddings)):
        metadata = {
            "text": doc.page_content[:1000],
            "source": doc.metadata.get("source", "unknown"),
            "filename": doc.metadata.get("filename", "unknown"),
            "chunk_index": doc.metadata.get("chunk_index", i),
        }
        vec_id = f"{doc.metadata.get('filename', 'doc')}_{i}"
        vectors.append({"id": vec_id, "values": embedding, "metadata": metadata})

    batch_size = 100
    for i in range(0, len(vectors), batch_size):
        batch = vectors[i : i + batch_size]
        index.upsert(vectors=batch, namespace=namespace)

    logger.info(f"Upserted {len(vectors)} vectors to Pinecone")
    return len(vectors)


def query_vectors(
    query: str,
    top_k: Optional[int] = None,
    namespace: str = "",
    filter_dict: Optional[Dict[str, Any]] = None,
) -> List[Document]:
    index = get_pinecone_index()
    query_embedding = embed_query(query)

    results = index.query(
        vector=query_embedding,
        top_k=top_k or settings.RETRIEVER_K,
        include_metadata=True,
        namespace=namespace,
        filter=filter_dict,
    )

    documents = []
    for match in results.matches:
        metadata = match.metadata or {}
        doc = Document(
            page_content=metadata.get("text", ""),
            metadata={
                "source": metadata.get("source", "unknown"),
                "filename": metadata.get("filename", "unknown"),
                "score": match.score,
                "chunk_index": metadata.get("chunk_index", 0),
            },
        )
        documents.append(doc)

    return documents


def hybrid_search(
    query: str,
    top_k: Optional[int] = None,
    namespace: str = "",
    filter_dict: Optional[Dict[str, Any]] = None,
) -> List[Document]:
    """Hybrid search combining dense vector search with metadata filtering."""
    return query_vectors(
        query=query,
        top_k=top_k,
        namespace=namespace,
        filter_dict=filter_dict,
    )


def delete_by_source(source: str, namespace: str = "") -> None:
    index = get_pinecone_index()
    index.delete(filter={"source": source}, namespace=namespace)
