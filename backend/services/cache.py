import hashlib
import json
import logging
from functools import wraps
from typing import Optional

logger = logging.getLogger(__name__)

_redis_client = None


def _get_redis():
    global _redis_client
    if _redis_client is None:
        try:
            import redis
            from backend.config.settings import get_settings

            settings = get_settings()
            _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
            _redis_client.ping()
        except Exception as e:
            logger.warning(f"Redis unavailable for caching: {e}")
            _redis_client = None
    return _redis_client


def _make_key(prefix: str, data: str) -> str:
    return f"{prefix}:{hashlib.sha256(data.encode()).hexdigest()}"


def cache_get(prefix: str, key_data: str) -> Optional[str]:
    client = _get_redis()
    if not client:
        return None
    try:
        return client.get(_make_key(prefix, key_data))
    except Exception as e:
        logger.warning(f"Cache get error: {e}")
        return None


def cache_set(prefix: str, key_data: str, value: str, ttl: int = 3600) -> None:
    client = _get_redis()
    if not client:
        return
    try:
        client.setex(_make_key(prefix, key_data), ttl, value)
    except Exception as e:
        logger.warning(f"Cache set error: {e}")


def cached_query(func):
    """Decorator to cache function results keyed by the first argument."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        query = kwargs.get("query") or (args[0] if args else "")
        cached = cache_get("query", str(query))
        if cached:
            logger.info("Cache hit for query")
            return json.loads(cached)

        result = func(*args, **kwargs)
        try:
            cache_set("query", str(query), json.dumps(result))
        except (TypeError, ValueError):
            pass
        return result

    return wrapper
