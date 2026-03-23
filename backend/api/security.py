"""Password hashing and JWT creation and validation.

Uses the ``bcrypt`` package directly. ``passlib`` is avoided: it is unmaintained and
breaks on bcrypt 4.1+ (removed ``__about__``), which caused startup failures during
seed/hashing.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
from jose import JWTError, jwt

from backend.config.settings import get_settings

settings = get_settings()

# bcrypt ignores bytes beyond 72 UTF-8 bytes
_MAX_PW_BYTES = 72


def hash_password(password: str) -> str:
    pw = password.encode("utf-8")[:_MAX_PW_BYTES]
    return bcrypt.hashpw(pw, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    if not plain or not hashed:
        return False
    try:
        pw = plain.encode("utf-8")[:_MAX_PW_BYTES]
        h = hashed.encode("utf-8") if isinstance(hashed, str) else hashed
        return bcrypt.checkpw(pw, h)
    except (ValueError, TypeError):
        return False


def create_access_token(subject_email: str, user_id: int, extra_claims: Optional[dict] = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": subject_email,
        "user_id": user_id,
        "exp": expire,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


def payload_from_token(token: str) -> Optional[dict]:
    try:
        return decode_token(token)
    except JWTError:
        return None
