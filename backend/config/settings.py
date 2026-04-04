from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Mistral
    MISTRAL_API_KEY: str = ""
    MISTRAL_MODEL: str = "mistral-large-latest"

    # HuggingFace Embeddings
    HUGGINGFACEHUB_API_TOKEN: str = ""
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_DIMENSIONS: int = 384
    # Set to false to run embeddings locally (sentence-transformers); avoids HF Inference API 403
    EMBEDDING_USE_INFERENCE: bool = True

    # Pinecone
    PINECONE_API_KEY: str = ""
    PINECONE_INDEX_NAME: str = "agentic-rag"
    PINECONE_CLOUD: str = "aws"
    PINECONE_REGION: str = "us-east-1"

    # Tavily
    TAVILY_API_KEY: str = ""

    # LangSmith
    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "agentic rag"
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"

    # Cloudinary
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""
    # Optional: POST /api/webhooks/cloudinary — set same value in Cloudinary notification URL header X-Finbot-Webhook-Secret
    CLOUDINARY_WEBHOOK_SECRET: str = ""
    # If webhook public_id has no finbot-docs/{id}/ prefix, attach new rows to this company
    CLOUDINARY_WEBHOOK_DEFAULT_COMPANY_ID: int = 1
    # After DB seed, upload sample .txt financial memos → Cloudinary.
    # Embedding into Pinecone happens when you call POST /api/sync-documents or POST /api/sync.
    SEED_SAMPLE_CLOUDINARY_DOCS: bool = True

    # Database (PostgreSQL)
    DATABASE_URL: str = "postgresql://finbot:aravind1234@localhost:5432/finbot"
    # LLM generates SELECTs (see backend/services/sql_generation.py); falls back to keyword ORM if False or on error
    SQL_AGENT_ENABLED: bool = True

    # App
    APP_NAME: str = "FinBot AI"
    DEBUG: bool = False
    UPLOAD_DIR: str = "data/uploads"
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    RETRIEVER_K: int = 5

    # Rate limiting
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_PERIOD: int = 60

    # Chat history (Postgres + prompts)
    CHAT_CONTEXT_MAX_MESSAGES: int = 24  # prior turns in router/retriever/sql string context
    CHAT_GENERATION_HISTORY_MESSAGES: int = 20  # prior turns as LangChain messages in the LLM

    # Auth (JWT) — set JWT_SECRET_KEY in production (min 32 random bytes)
    JWT_SECRET_KEY: str = "change-me-in-production-use-openssl-rand-hex-32"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    # Single seeded user (override in .env). Password must be ≥ 8 chars for /auth/register validation.
    DEMO_SEED_EMAIL: str = "aravind@finbot.com"
    DEMO_SEED_PASSWORD: str = "aravind1234"
    DEMO_SEED_FULL_NAME: str = "Aravind"
    # If you changed DEMO_SEED_EMAIL (or have an old user_id on companies), set True once on
    # startup to assign every Company row to the current seed user — then set False again.
    # Do not use True in production multi-tenant.
    DEMO_SEED_LINK_ALL_COMPANIES: bool = False

    model_config = {"env_file": ".env", "case_sensitive": True}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
