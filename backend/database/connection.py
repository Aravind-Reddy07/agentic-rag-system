from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from backend.config.settings import get_settings

settings = get_settings()

connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

# pool_pre_ping: drop stale connections (fixes "server closed the connection unexpectedly"
# after DB restart, idle timeout, or Docker/WSL network blips).
# pool_recycle: avoid long-lived sockets dropped by firewalls or Postgres idle_session_timeout.
_engine_kwargs = {
    "connect_args": connect_args,
    "pool_pre_ping": True,
    "pool_recycle": 3600,
}
if not settings.DATABASE_URL.startswith("sqlite"):
    _engine_kwargs["pool_size"] = 5
    _engine_kwargs["max_overflow"] = 10

engine = create_engine(settings.DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ORM session hooks (tenancy + manual sync); must load after SessionLocal exists
from backend.database.listeners import register_financial_embedding_listeners  # noqa: E402

register_financial_embedding_listeners()
