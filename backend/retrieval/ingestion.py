import os
import re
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

DOC_TYPE_PATTERNS = {
    "invoice": r"invoice|bill\s*to|amount\s*due|payment\s*terms|invoice\s*number|inv\s*#",
    "expense_report": r"expense\s*report|reimbursement|expense\s*category|travel\s*expense",
    "profit_loss": r"profit\s*(and|&)\s*loss|income\s*statement|net\s*income|gross\s*profit|revenue|operating\s*expenses",
    "balance_sheet": r"balance\s*sheet|total\s*assets|total\s*liabilities|shareholders?\s*equity|current\s*assets",
    "cash_flow": r"cash\s*flow|operating\s*activities|investing\s*activities|financing\s*activities",
    "tax": r"tax\s*return|taxable\s*income|tax\s*liability|w-2|1099|deductions|withholding",
    "payroll": r"payroll|salary|wages|gross\s*pay|net\s*pay|pay\s*stub|employee\s*compensation",
    "budget": r"budget|forecast|projected|planned\s*vs\s*actual|variance\s*analysis",
}


def detect_document_type(text: str) -> str:
    text_lower = text[:3000].lower()
    scores = {}
    for doc_type, pattern in DOC_TYPE_PATTERNS.items():
        matches = re.findall(pattern, text_lower)
        if matches:
            scores[doc_type] = len(matches)

    if scores:
        return max(scores, key=scores.get)
    return "general"


def load_document(file_path: str) -> List[Document]:
    ext = Path(file_path).suffix.lower()
    loader_cls = LOADER_MAP.get(ext)
    if not loader_cls:
        raise ValueError(f"Unsupported file type: {ext}")

    loader = loader_cls(file_path)
    docs = loader.load()

    full_text = " ".join(doc.page_content for doc in docs)
    doc_type = detect_document_type(full_text)

    for doc in docs:
        doc.metadata["source"] = file_path
        doc.metadata["filename"] = Path(file_path).name
        doc.metadata["doc_type"] = doc_type

    logger.info(f"Detected document type: {doc_type} for {Path(file_path).name}")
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


def ingest_from_bytes(file_bytes: bytes, filename: str, cloudinary_url: str = "") -> List[Document]:
    """Ingest a file from raw bytes (already uploaded to Cloudinary)."""
    import tempfile

    ext = Path(filename).suffix.lower()
    if ext not in LOADER_MAP:
        raise ValueError(f"Unsupported file type: {ext}")

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    try:
        docs = load_document(tmp_path)
        for doc in docs:
            doc.metadata["filename"] = filename
            doc.metadata["source"] = cloudinary_url or filename
        chunks = chunk_documents(docs)
        logger.info(f"Created {len(chunks)} chunks from bytes ({filename})")
        return chunks
    finally:
        os.unlink(tmp_path)


def ingest_directory(directory: str) -> List[Document]:
    logger.info(f"Ingesting directory: {directory}")
    docs = load_documents_from_directory(directory)
    chunks = chunk_documents(docs)
    logger.info(f"Created {len(chunks)} chunks from {len(docs)} documents")
    return chunks
