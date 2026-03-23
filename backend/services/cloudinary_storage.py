import logging
from io import BytesIO
from typing import List, Optional

import cloudinary
import cloudinary.uploader
import cloudinary.api
import requests

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_configured = False

# Root folder; uploads use ``{DEFAULT_DOCS_PREFIX}/{company_id}/filename`` for tenant isolation.
DEFAULT_DOCS_PREFIX = "finbot-docs"


def company_folder(company_id: int) -> str:
    """Structured path: finbot-docs/<company_id> (multi-tenant)."""
    return f"{DEFAULT_DOCS_PREFIX}/{int(company_id)}"


def company_id_from_public_id(public_id: str) -> Optional[int]:
    """Parse ``finbot-docs/{company_id}/...`` → company_id, else None."""
    if not public_id or not public_id.startswith(f"{DEFAULT_DOCS_PREFIX}/"):
        return None
    rest = public_id[len(DEFAULT_DOCS_PREFIX) + 1 :]
    if "/" not in rest:
        return None
    first, _, _ = rest.partition("/")
    return int(first) if first.isdigit() else None


def is_legacy_flat_public_id(public_id: str) -> bool:
    """True for ``finbot-docs/file.ext`` (no company subfolder)."""
    if not public_id.startswith(f"{DEFAULT_DOCS_PREFIX}/"):
        return False
    rest = public_id[len(DEFAULT_DOCS_PREFIX) + 1 :]
    return "/" not in rest


def _configure():
    global _configured
    if not _configured:
        cloudinary.config(
            cloud_name=settings.CLOUDINARY_CLOUD_NAME,
            api_key=settings.CLOUDINARY_API_KEY,
            api_secret=settings.CLOUDINARY_API_SECRET,
            secure=True,
        )
        _configured = True


def upload_file(
    file_bytes: bytes,
    filename: str,
    content_type: str = "auto",
    folder: Optional[str] = None,
    company_id: Optional[int] = None,
) -> dict:
    """Upload a file to Cloudinary and return url + public_id.

    Prefer ``company_id`` so objects land under ``finbot-docs/{company_id}/...``.
    Legacy: pass ``folder`` explicitly, or defaults to ``finbot-docs``.
    """
    _configure()
    if folder is None:
        folder = company_folder(int(company_id)) if company_id is not None else DEFAULT_DOCS_PREFIX
    resource_type = "raw"
    if content_type.startswith("image/"):
        resource_type = "image"

    result = cloudinary.uploader.upload(
        BytesIO(file_bytes),
        public_id=f"{folder}/{filename}",
        resource_type=resource_type,
        overwrite=True,
        use_filename=True,
        unique_filename=False,
    )
    logger.info(f"Uploaded {filename} to Cloudinary: {result['secure_url']}")
    return {
        "url": result["secure_url"],
        "public_id": result["public_id"],
        "bytes": result.get("bytes", 0),
        "format": result.get("format", ""),
    }


def download_file(cloudinary_url: str) -> Optional[bytes]:
    """Download raw file bytes from a Cloudinary URL."""
    try:
        resp = requests.get(cloudinary_url, timeout=30)
        resp.raise_for_status()
        return resp.content
    except Exception as e:
        logger.error(f"Failed to download from Cloudinary: {e}")
        return None


def delete_file(public_id: str, resource_type: str = "raw") -> bool:
    """Delete a file from Cloudinary by its public_id."""
    _configure()
    try:
        result = cloudinary.uploader.destroy(public_id, resource_type=resource_type)
        return result.get("result") == "ok"
    except Exception as e:
        logger.error(f"Failed to delete {public_id} from Cloudinary: {e}")
        return False


def list_resources(
    prefix: str = DEFAULT_DOCS_PREFIX,
    resource_type: str = "raw",
    max_results: int = 500,
) -> List[dict]:
    """List assets in Cloudinary under the given prefix (e.g. finbot-docs).

    Returns a list of dicts with public_id, secure_url, bytes, format, etc.
    Used to sync Cloudinary → Postgres when files were uploaded outside the app.
    """
    _configure()
    out: List[dict] = []
    next_cursor: Optional[str] = None
    while True:
        opts = {
            "resource_type": resource_type,
            "prefix": prefix,
            "max_results": min(max_results, 500),
        }
        if next_cursor:
            opts["next_cursor"] = next_cursor
        try:
            result = cloudinary.api.resources(**opts)
        except Exception as e:
            logger.error(f"Cloudinary list_resources failed: {e}")
            break
        resources = result.get("resources") or []
        out.extend(resources)
        next_cursor = result.get("next_cursor")
        if not next_cursor or len(resources) == 0:
            break
    return out
