import logging
import os
import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.config.settings import get_settings
from backend.retrieval.ingestion import ingest_file
from backend.retrieval.vectorstore import upsert_documents
from backend.services.queue import publish_task
from backend.utils.guardrails import validate_file

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter()


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    is_valid, error = validate_file(file.filename, file.size or 0)
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)

    file_id = str(uuid.uuid4())[:8]
    file_path = os.path.join(settings.UPLOAD_DIR, f"{file_id}_{file.filename}")
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    try:
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")

    queued = publish_task("ingestion", {"file_path": file_path, "file_id": file_id})
    if queued:
        return {
            "message": "File queued for processing",
            "file_id": file_id,
            "filename": file.filename,
            "status": "queued",
        }

    try:
        chunks = ingest_file(file_path)
        num_vectors = upsert_documents(chunks)
        return {
            "message": "File processed successfully",
            "file_id": file_id,
            "filename": file.filename,
            "chunks": len(chunks),
            "vectors_stored": num_vectors,
            "status": "completed",
        }
    except Exception as e:
        logger.error(f"Ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")
