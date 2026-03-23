"""FastAPI dependencies: auth + tenant context."""
from dataclasses import dataclass
from typing import List

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.api.security import payload_from_token
from backend.database.connection import get_db
from backend.database.models import User
from backend.services.tenancy import company_ids_for_user

security = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    company_ids: List[int]


async def get_auth_context(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> AuthContext:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    payload = payload_from_token(credentials.credentials)
    if not payload or "user_id" not in payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == int(payload["user_id"])).first()
    if not user or user.is_active != "true":
        raise HTTPException(status_code=401, detail="User inactive or not found")
    cids = company_ids_for_user(db, user.id)
    return AuthContext(user=user, company_ids=cids)
