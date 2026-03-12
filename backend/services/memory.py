import json
import logging
from datetime import datetime
from typing import Dict, List

logger = logging.getLogger(__name__)

_redis_client = None
_memory_store: Dict[str, List[dict]] = {}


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
            logger.warning(
                f"Redis unavailable for memory, using in-memory fallback: {e}"
            )
            _redis_client = None
    return _redis_client


def store_message(session_id: str, role: str, content: str) -> None:
    message = {
        "role": role,
        "content": content,
        "timestamp": datetime.utcnow().isoformat(),
    }

    client = _get_redis()
    if client:
        try:
            key = f"chat:{session_id}"
            client.rpush(key, json.dumps(message))
            client.expire(key, 86400)
            return
        except Exception as e:
            logger.warning(f"Redis store failed, using fallback: {e}")

    if session_id not in _memory_store:
        _memory_store[session_id] = []
    _memory_store[session_id].append(message)


def get_history(session_id: str, limit: int = 20) -> List[dict]:
    client = _get_redis()
    if client:
        try:
            key = f"chat:{session_id}"
            messages = client.lrange(key, -limit, -1)
            return [json.loads(m) for m in messages]
        except Exception as e:
            logger.warning(f"Redis fetch failed, using fallback: {e}")

    return _memory_store.get(session_id, [])[-limit:]


def clear_history(session_id: str) -> None:
    client = _get_redis()
    if client:
        try:
            client.delete(f"chat:{session_id}")
        except Exception:
            pass
    _memory_store.pop(session_id, None)
