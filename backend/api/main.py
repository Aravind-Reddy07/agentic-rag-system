import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import auth, chats, data, health, query, search, summarize, upload, webhooks
from backend.config.settings import get_settings
from backend.database.models import Base
from backend.database.connection import engine
from backend.database.schema_upgrade import ensure_schema_matches_models
from backend.database.seed import seed_database
from backend.utils.logging import setup_logging

settings = get_settings()
setup_logging()
logger = logging.getLogger(__name__)

if settings.LANGSMITH_TRACING:
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.LANGSMITH_API_KEY
    os.environ["LANGSMITH_PROJECT"] = settings.LANGSMITH_PROJECT
    os.environ["LANGSMITH_ENDPOINT"] = settings.LANGSMITH_ENDPOINT


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    ensure_schema_matches_models(engine)
    seed_database()
    logger.info(f"Starting {settings.APP_NAME}")

    # Manual embedding mode:
    # Do not enqueue background embedding jobs on startup.
    # Use POST /api/sync-documents to embed any remaining unembedded rows.

    yield
    logger.info("Shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    description="FinBot AI — Intelligent financial document assistant powered by LangGraph (manual sync mode)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging(request: Request, call_next):
    request_id = str(uuid.uuid4())[:8]
    start = time.time()
    logger.info(f"[{request_id}] {request.method} {request.url.path}")
    response = await call_next(request)
    elapsed = time.time() - start
    logger.info(f"[{request_id}] {response.status_code} ({elapsed:.3f}s)")
    return response


app.include_router(health.router, tags=["Health"])
app.include_router(auth.router, prefix="/api", tags=["Auth"])
app.include_router(upload.router, prefix="/api", tags=["Upload"])
app.include_router(query.router, prefix="/api", tags=["Query"])
app.include_router(chats.router, prefix="/api", tags=["Chats"])
app.include_router(search.router, prefix="/api", tags=["Search"])
app.include_router(summarize.router, prefix="/api", tags=["Summarize"])
app.include_router(data.router, prefix="/api", tags=["Data"])
app.include_router(webhooks.router, prefix="/api", tags=["Webhooks"])
