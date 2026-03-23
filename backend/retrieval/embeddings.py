from typing import List, Union

from langchain_core.embeddings import Embeddings
from langchain_huggingface import HuggingFaceEmbeddings, HuggingFaceEndpointEmbeddings

from backend.config.settings import get_settings

settings = get_settings()

_embeddings: Union[HuggingFaceEndpointEmbeddings, HuggingFaceEmbeddings, None] = None


def get_embeddings() -> Embeddings:
    global _embeddings
    if _embeddings is None:
        if settings.EMBEDDING_USE_INFERENCE and settings.HUGGINGFACEHUB_API_TOKEN:
            _embeddings = HuggingFaceEndpointEmbeddings(
                model=settings.EMBEDDING_MODEL,
                huggingfacehub_api_token=settings.HUGGINGFACEHUB_API_TOKEN,
            )
        else:
            # Local embeddings via sentence-transformers; no HF Inference API or token needed
            _embeddings = HuggingFaceEmbeddings(
                model_name=settings.EMBEDDING_MODEL,
                model_kwargs={"device": "cpu"},
            )
    return _embeddings


def embed_texts(texts: List[str]) -> List[List[float]]:
    return get_embeddings().embed_documents(texts)


def embed_query(query: str) -> List[float]:
    return get_embeddings().embed_query(query)
