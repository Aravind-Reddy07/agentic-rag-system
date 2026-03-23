"""Resolve companies visible to a user (multi-tenant isolation).

Uses ``user_company_memberships`` (teams / multi-org) and falls back to
``companies.user_id`` so legacy rows stay visible until backfill runs.
"""
from typing import List

from sqlalchemy.orm import Session

from backend.database.models import Company, UserCompanyMembership


def ensure_membership(
    db: Session, user_id: int, company_id: int, role: str = "owner"
) -> None:
    """Idempotently add a membership row."""
    exists = (
        db.query(UserCompanyMembership)
        .filter(
            UserCompanyMembership.user_id == user_id,
            UserCompanyMembership.company_id == company_id,
        )
        .first()
    )
    if exists:
        return
    db.add(UserCompanyMembership(user_id=user_id, company_id=company_id, role=role))


def sync_memberships_from_company_owners(db: Session) -> None:
    """Ensure every ``companies.user_id`` has a matching membership row."""
    for c in db.query(Company).filter(Company.user_id.isnot(None)).all():
        ensure_membership(db, int(c.user_id), int(c.id), "owner")


def company_ids_for_user(db: Session, user_id: int) -> List[int]:
    """All company IDs the user may access (membership ∪ direct owner)."""
    ids: set[int] = set()
    for (cid,) in (
        db.query(UserCompanyMembership.company_id)
        .filter(UserCompanyMembership.user_id == user_id)
        .all()
    ):
        ids.add(int(cid))
    for (cid,) in db.query(Company.id).filter(Company.user_id == user_id).all():
        ids.add(int(cid))
    return sorted(ids)


def user_owns_company(db: Session, user_id: int, company_id: int) -> bool:
    if (
        db.query(UserCompanyMembership)
        .filter(
            UserCompanyMembership.user_id == user_id,
            UserCompanyMembership.company_id == company_id,
        )
        .first()
    ):
        return True
    return (
        db.query(Company)
        .filter(Company.id == company_id, Company.user_id == user_id)
        .first()
        is not None
    )
