import logging
import sys

from backend.retrieval.ingestion import ingest_file
from backend.retrieval.vectorstore import upsert_documents
from backend.services.queue import consume_tasks
from backend.utils.logging import setup_logging

setup_logging()
logger = logging.getLogger(__name__)


def process_ingestion(payload: dict) -> None:
    file_path = payload.get("file_path")
    file_id = payload.get("file_id")

    if not file_path:
        logger.error("No file_path in payload")
        return

    logger.info(f"Processing file {file_id}: {file_path}")
    try:
        chunks = ingest_file(file_path)
        num_vectors = upsert_documents(chunks)
        logger.info(
            f"Completed {file_id}: {len(chunks)} chunks, {num_vectors} vectors"
        )
    except Exception as e:
        logger.error(f"Failed to process {file_id}: {e}")


if __name__ == "__main__":
    logger.info("Starting ingestion worker")
    try:
        consume_tasks("ingestion", process_ingestion)
    except KeyboardInterrupt:
        logger.info("Worker stopped")
        sys.exit(0)
