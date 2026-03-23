import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from backend.api.deps import AuthContext, get_auth_context
from backend.database.connection import get_db
from backend.services.document_service import document_service
from backend.services.tenancy import user_owns_company
from backend.utils.guardrails import validate_file

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/upload")
async def upload_document(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    file: UploadFile = File(...),
    company_id: Optional[int] = Form(None),
):
    is_valid, error = validate_file(file.filename, file.size or 0)
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)

    cid = company_id
    if cid is None:
        if not ctx.company_ids:
            raise HTTPException(status_code=400, detail="No company linked to your account")
        cid = ctx.company_ids[0]
    elif not user_owns_company(db, ctx.user.id, cid):
        raise HTTPException(status_code=403, detail="Not allowed for this company")

    file_bytes = await file.read()

    try:
        result = document_service.upload_and_process(
            file_bytes=file_bytes,
            filename=file.filename,
            content_type=file.content_type or "application/octet-stream",
            company_id=cid,
        )
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

    return result


@router.get("/upload/status/{task_id}")
async def upload_status(task_id: str):
    """Check the status of an async embedding task."""
    return document_service.get_task_status(task_id)
