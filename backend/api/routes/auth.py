"""Register, login, JWT — all chats and financial data are scoped to the authenticated user."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from backend.api.deps import AuthContext, get_auth_context
from backend.api.security import create_access_token, hash_password, verify_password
from backend.database.connection import get_db
from backend.database.models import User, Company
from backend.services.tenancy import ensure_membership

logger = logging.getLogger(__name__)
router = APIRouter()


class RegisterBody(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)
    full_name: str = Field(default="", max_length=200)


class LoginBody(BaseModel):
    email: EmailStr
    password: str = Field(..., max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    company_ids: list[int]


@router.post("/auth/register", response_model=TokenResponse)
def register(body: RegisterBody, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(
        email=body.email.lower(),
        hashed_password=hash_password(body.password),
        full_name=body.full_name or "",
        is_active="true",
    )
    db.add(user)
    db.flush()
    company = Company(
        user_id=user.id,
        name=f"{(body.full_name or body.email.split('@')[0])}'s Organization",
        industry="General",
    )
    db.add(company)
    db.flush()
    ensure_membership(db, user.id, company.id, "owner")
    db.commit()
    db.refresh(user)
    token = create_access_token(user.email, user.id)
    logger.info(f"Registered user {user.id} {user.email}")
    return TokenResponse(access_token=token, user_id=user.id, email=user.email)


@router.post("/auth/login", response_model=TokenResponse)
def login(body: LoginBody, db: Session = Depends(get_db)):
    email_key = body.email.strip().lower()
    user = db.query(User).filter(User.email == email_key).first()
    if not user:
        logger.warning("Login failed: no user for email %s", email_key)
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    if not verify_password(body.password, user.hashed_password):
        logger.warning("Login failed: bad password for email %s", email_key)
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    if user.is_active != "true":
        raise HTTPException(status_code=403, detail="Account disabled")
    token = create_access_token(user.email, user.id)
    return TokenResponse(access_token=token, user_id=user.id, email=user.email)


@router.get("/auth/me", response_model=UserOut)
def me(ctx: AuthContext = Depends(get_auth_context)):
    return UserOut(
        id=ctx.user.id,
        email=ctx.user.email,
        full_name=ctx.user.full_name or "",
        company_ids=ctx.company_ids,
    )
