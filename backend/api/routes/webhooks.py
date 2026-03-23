"""Inbound webhooks — Cloudinary upload notifications → Postgres (pending embed)."""
import logging
from typing import Any, List

from fastapi import APIRouter, Header, HTTPException, Request

from backend.config.settings import get_settings
from backend.services.document_service import document_service

logger = logging.getLogger(__name__)
router = APIRouter()


def _normalize_items(payload: Any) -> List[dict]:
    """Cloudinary may send one resource or a list under ``resources``."""
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    if "resources" in payload:
        raw = payload["resources"]
        if isinstance(raw, list):
            return [x for x in raw if isinstance(x, dict)]
    if payload.get("public_id"):
        return [payload]
    return []


@router.post("/webhooks/cloudinary")
async def cloudinary_upload_webhook(
    request: Request,
    x_finbot_webhook_secret: str | None = Header(default=None, alias="X-Finbot-Webhook-Secret"),
):
    """After each upload, Cloudinary POSTs here (configure in Upload preset → Notification URL).

    If ``CLOUDINARY_WEBHOOK_SECRET`` is set, send the same value either as header
    **X-Finbot-Webhook-Secret** or as query param **?secret=** on the notification URL.

    Company is inferred from ``public_id`` when it matches ``finbot-docs/{company_id}/...``;
    otherwise ``CLOUDINARY_WEBHOOK_DEFAULT_COMPANY_ID`` is used.
    """
    settings = get_settings()
    expected = (settings.CLOUDINARY_WEBHOOK_SECRET or "").strip()
    if expected:
        got_header = (x_finbot_webhook_secret or "").strip()
        got_query = (request.query_params.get("secret") or "").strip()
        if got_header != expected and got_query != expected:
            raise HTTPException(status_code=401, detail="Invalid webhook secret")

    ct = (request.headers.get("content-type") or "").lower()
    if "application/json" in ct:
        payload = await request.json()
    else:
        form = await request.form()
        payload = {k: form.get(k) for k in form.keys()}

    items = _normalize_items(payload)
    if not items:
        logger.warning("Cloudinary webhook: empty or unknown payload keys=%s", list(payload.keys()) if isinstance(payload, dict) else type(payload))
        return {"processed": 0, "results": [], "hint": "expected public_id + secure_url (JSON or form)"}

    results = []
    default_cid = int(getattr(settings, "CLOUDINARY_WEBHOOK_DEFAULT_COMPANY_ID", 1) or 1)

    for item in items:
        public_id = item.get("public_id") or item.get("publicId")
        secure_url = item.get("secure_url") or item.get("url")
        if not public_id or not secure_url:
            results.append({"status": "skipped", "reason": "missing public_id or secure_url", "item": str(item)[:200]})
            continue
        fmt = item.get("format") or item.get("resource_type")
        bsz = item.get("bytes")
        try:
            bsz_i = int(bsz) if bsz is not None else None
        except (TypeError, ValueError):
            bsz_i = None
        out = document_service.ingest_cloudinary_upload_notification(
            public_id=str(public_id),
            secure_url=str(secure_url),
            default_company_id=default_cid,
            fmt=str(fmt) if fmt else None,
            bytes_size=bsz_i,
        )
        results.append(out)

    return {"processed": len(results), "results": results}
