from typing import List

from langchain_openai import OpenAIEmbeddings

from backend.config.settings import get_settings

settings = get_settings()

_embeddings = None


def get_embeddings() -> OpenAIEmbeddings:
    global _embeddings
    if _embeddings is None:
        _embeddings = OpenAIEmbeddings(
            model=settings.EMBEDDING_MODEL,
            openai_api_key=settings.OPENAI_API_KEY,
        )
    return _embeddings


def embed_texts(texts: List[str]) -> List[List[float]]:
    return get_embeddings().embed_documents(texts)


def embed_query(query: str) -> List[float]:
    return get_embeddings().embed_query(query)
