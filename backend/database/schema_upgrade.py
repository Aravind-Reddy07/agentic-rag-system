"""Align older databases with current SQLAlchemy models.

`Base.metadata.create_all()` only creates *missing* tables; it does **not** add new
columns to existing tables. This module applies idempotent ALTERs for auth / tenancy.
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


def _column_names(engine: Engine, table: str) -> set[str]:
    insp = inspect(engine)
    if not insp.has_table(table):
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def ensure_schema_matches_models(engine: Engine) -> None:
    """Add missing columns and indexes (PostgreSQL + SQLite)."""
    dialect = engine.dialect.name

    with engine.begin() as conn:
        insp = inspect(engine)
        if not insp.has_table("users"):
            if dialect == "postgresql":
                conn.execute(
                    text(
                        """
                        CREATE TABLE users (
                            id SERIAL PRIMARY KEY,
                            email VARCHAR(255) NOT NULL UNIQUE,
                            hashed_password VARCHAR(255) NOT NULL,
                            full_name VARCHAR(200) DEFAULT '',
                            is_active VARCHAR(10) DEFAULT 'true',
                            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
                        )
                        """
                    )
                )
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)"))
            else:
                conn.execute(
                    text(
                        """
                        CREATE TABLE users (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            email VARCHAR(255) NOT NULL UNIQUE,
                            hashed_password VARCHAR(255) NOT NULL,
                            full_name VARCHAR(200) DEFAULT '',
                            is_active VARCHAR(10) DEFAULT 'true',
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        )
                        """
                    )
                )
            logger.info("Created table users (legacy DB had no auth tables)")

    # Fresh column checks (new connection state after possible DDL)
    if _column_names(engine, "companies") and "user_id" not in _column_names(engine, "companies"):
        with engine.begin() as conn:
            if dialect == "postgresql":
                conn.execute(
                    text("ALTER TABLE companies ADD COLUMN user_id INTEGER REFERENCES users (id)")
                )
                conn.execute(
                    text("CREATE INDEX IF NOT EXISTS ix_companies_user_id ON companies (user_id)")
                )
            else:
                conn.execute(text("ALTER TABLE companies ADD COLUMN user_id INTEGER REFERENCES users (id)"))
            logger.info("Added companies.user_id for multi-tenant ownership")

    if _column_names(engine, "chat_sessions") and "user_id" not in _column_names(
        engine, "chat_sessions"
    ):
        with engine.begin() as conn:
            if dialect == "postgresql":
                conn.execute(
                    text(
                        "ALTER TABLE chat_sessions ADD COLUMN user_id INTEGER REFERENCES users (id)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_chat_sessions_user_id ON chat_sessions (user_id)"
                    )
                )
            else:
                conn.execute(
                    text(
                        "ALTER TABLE chat_sessions ADD COLUMN user_id INTEGER REFERENCES users (id)"
                    )
                )
            logger.info("Added chat_sessions.user_id for per-user chat isolation")

    if _column_names(engine, "documents") and "embedding_started_at" not in _column_names(
        engine, "documents"
    ):
        with engine.begin() as conn:
            if dialect == "postgresql":
                conn.execute(
                    text(
                        "ALTER TABLE documents ADD COLUMN embedding_started_at TIMESTAMP WITHOUT TIME ZONE"
                    )
                )
            else:
                conn.execute(text("ALTER TABLE documents ADD COLUMN embedding_started_at TIMESTAMP"))
            logger.info("Added documents.embedding_started_at for embed claim / stale recovery")

    if not inspect(engine).has_table("user_company_memberships"):
        with engine.begin() as conn:
            if dialect == "postgresql":
                conn.execute(
                    text(
                        """
                        CREATE TABLE user_company_memberships (
                            id SERIAL PRIMARY KEY,
                            user_id INTEGER NOT NULL REFERENCES users (id),
                            company_id INTEGER NOT NULL REFERENCES companies (id),
                            role VARCHAR(32) NOT NULL DEFAULT 'owner',
                            CONSTRAINT uq_user_company_membership UNIQUE (user_id, company_id)
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_user_company_memberships_user_id "
                        "ON user_company_memberships (user_id)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_user_company_memberships_company_id "
                        "ON user_company_memberships (company_id)"
                    )
                )
            else:
                conn.execute(
                    text(
                        """
                        CREATE TABLE user_company_memberships (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL REFERENCES users (id),
                            company_id INTEGER NOT NULL REFERENCES companies (id),
                            role VARCHAR(32) NOT NULL DEFAULT 'owner',
                            UNIQUE (user_id, company_id)
                        )
                        """
                    )
                )
            logger.info("Created user_company_memberships for multi-user / multi-org tenancy")

    if _column_names(engine, "chat_sessions") and "company_id" not in _column_names(
        engine, "chat_sessions"
    ):
        with engine.begin() as conn:
            if dialect == "postgresql":
                conn.execute(
                    text(
                        "ALTER TABLE chat_sessions ADD COLUMN company_id INTEGER REFERENCES companies (id)"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_chat_sessions_company_id ON chat_sessions (company_id)"
                    )
                )
            else:
                conn.execute(
                    text(
                        "ALTER TABLE chat_sessions ADD COLUMN company_id INTEGER REFERENCES companies (id)"
                    )
                )
            logger.info("Added chat_sessions.company_id for per-thread org context")

    _backfill_user_company_memberships(engine, dialect)


def _backfill_user_company_memberships(engine: Engine, dialect: str) -> None:
    """Mirror companies.user_id into membership rows (idempotent)."""
    if not inspect(engine).has_table("user_company_memberships") or not inspect(engine).has_table(
        "companies"
    ):
        return
    with engine.begin() as conn:
        if dialect == "postgresql":
            conn.execute(
                text(
                    """
                    INSERT INTO user_company_memberships (user_id, company_id, role)
                    SELECT c.user_id, c.id, 'owner'
                    FROM companies c
                    WHERE c.user_id IS NOT NULL
                    ON CONFLICT (user_id, company_id) DO NOTHING
                    """
                )
            )
        else:
            conn.execute(
                text(
                    """
                    INSERT OR IGNORE INTO user_company_memberships (user_id, company_id, role)
                    SELECT user_id, id, 'owner' FROM companies WHERE user_id IS NOT NULL
                    """
                )
            )
