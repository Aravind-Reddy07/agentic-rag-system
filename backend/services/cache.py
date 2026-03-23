import hashlib
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

_cache_store: Dict[str, str] = {}


def _make_key(prefix: str, data: str) -> str:
    return f"{prefix}:{hashlib.sha256(data.encode()).hexdigest()}"


def cache_get(prefix: str, key_data: str) -> Optional[str]:
    return _cache_store.get(_make_key(prefix, key_data))


def cache_set(prefix: str, key_data: str, value: str, ttl: int = 3600) -> None:
    _cache_store[_make_key(prefix, key_data)] = value
