import os
import logging
from pathlib import Path
from typing import List

from langchain_core.documents import Document
from langchain_community.document_loaders import (
    PyPDFLoader,
    TextLoader,
    UnstructuredMarkdownLoader,
    WebBaseLoader,
)

from backend.retrieval.chunking import chunk_documents

logger = logging.getLogger(__name__)

LOADER_MAP = {
    ".pdf": PyPDFLoader,
    ".txt": TextLoader,
    ".md": UnstructuredMarkdownLoader,
}


def load_document(file_path: str) -> List[Document]:
    ext = Path(file_path).suffix.lower()
    loader_cls = LOADER_MAP.get(ext)
    if not loader_cls:
        raise ValueError(f"Unsupported file type: {ext}")

    loader = loader_cls(file_path)
    docs = loader.load()

    for doc in docs:
        doc.metadata["source"] = file_path
        doc.metadata["filename"] = Path(file_path).name

    return docs


def load_documents_from_directory(directory: str) -> List[Document]:
    all_docs = []
    for root, _, files in os.walk(directory):
        for fname in files:
            fpath = os.path.join(root, fname)
            ext = Path(fpath).suffix.lower()
            if ext in LOADER_MAP:
                try:
                    docs = load_document(fpath)
                    all_docs.extend(docs)
                except Exception as e:
                    logger.warning(f"Failed to load {fpath}: {e}")
    return all_docs


def load_from_urls(urls: List[str]) -> List[Document]:
    docs = [WebBaseLoader(url).load() for url in urls]
    return [item for sublist in docs for item in sublist]


def ingest_file(file_path: str) -> List[Document]:
    logger.info(f"Ingesting file: {file_path}")
    docs = load_document(file_path)
    chunks = chunk_documents(docs)
    logger.info(f"Created {len(chunks)} chunks from {file_path}")
    return chunks


def ingest_directory(directory: str) -> List[Document]:
    logger.info(f"Ingesting directory: {directory}")
    docs = load_documents_from_directory(directory)
    chunks = chunk_documents(docs)
    logger.info(f"Created {len(chunks)} chunks from {len(docs)} documents")
    return chunks
