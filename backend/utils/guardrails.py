import re
import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"ignore\s+(all\s+)?above",
    r"disregard\s+(all\s+)?previous",
    r"forget\s+(all\s+)?(your\s+)?instructions",
    r"you\s+are\s+now\s+a",
    r"act\s+as\s+if",
    r"pretend\s+(you\s+are|to\s+be)",
    r"new\s+instructions:",
    r"system\s*prompt:",
    r"\[INST\]",
    r"<\|im_start\|>",
]

MAX_QUERY_LENGTH = 5000
MAX_FILE_SIZE_MB = 50
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}


def validate_query(query: str) -> Tuple[bool, Optional[str]]:
    if not query or not query.strip():
        return False, "Query cannot be empty"

    if len(query) > MAX_QUERY_LENGTH:
        return False, f"Query exceeds maximum length of {MAX_QUERY_LENGTH} characters"

    query_lower = query.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, query_lower):
            logger.warning(f"Potential prompt injection detected: {query[:100]}...")
            return False, "Query contains potentially unsafe content"

    return True, None


def validate_file(filename: str, file_size: int) -> Tuple[bool, Optional[str]]:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        return (
            False,
            f"Unsupported file type: {ext}. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
        return False, f"File exceeds maximum size of {MAX_FILE_SIZE_MB}MB"

    return True, None


def sanitize_output(text: str) -> str:
    text = re.sub(
        r"<script[^>]*>.*?</script>", "", text, flags=re.DOTALL | re.IGNORECASE
    )
    text = re.sub(
        r"<iframe[^>]*>.*?</iframe>", "", text, flags=re.DOTALL | re.IGNORECASE
    )
    return text
