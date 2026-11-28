from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
DEV_DEFAULT_SECRET_KEY = "dev-insecure-secret-key-change-before-production"


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "ResearchIQ"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"

    # Security & CORS
    SECRET_KEY: str = Field(
        default=DEV_DEFAULT_SECRET_KEY,
        min_length=16,
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=5, le=1440)
    REQUIRE_AUTH: bool = False
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = Field(default=180, ge=1)
    RATE_LIMIT_AI_REQUESTS_PER_MINUTE: int = Field(default=40, ge=1)
    RATE_LIMIT_AUTH_REQUESTS_PER_MINUTE: int = Field(default=30, ge=1)

    # PostgreSQL / SQLAlchemy
    POSTGRES_USER: str = "researchiq"
    POSTGRES_PASSWORD: str = "researchiq_dev_password"
    POSTGRES_DB: str = "researchiq"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str | None = None

    # External services (used in subsequent phases)
    QDRANT_MODE: str = "server"  # "server" (host/port/url) or "local" (on-disk path)
    QDRANT_URL: str = ""
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_API_KEY: str = ""
    QDRANT_LOCAL_PATH: str = "./storage/qdrant"
    QDRANT_COLLECTION: str = "researchiq_chunks"

    NEO4J_MODE: str = "server"  # "server" (bolt://) or "local" (embedded NetworkX JSON store)
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = ""
    NEO4J_LOCAL_PATH: str = "./storage/knowledge_graph.json"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_FALLBACK_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: float = Field(default=20.0, ge=5.0, le=300.0)
    GEMINI_MAX_RETRIES: int = Field(default=2, ge=1, le=5)
    GEMINI_TEMPERATURE: float = 0.1
    ENABLE_LLM_QUERY_REWRITE: bool = True
    EMBEDDING_MODEL: str = "BAAI/bge-base-en-v1.5"
    EMBEDDING_BATCH_SIZE: int = 32
    EMBEDDING_DEVICE: str = "cpu"
    RERANKER_MODEL: str = "BAAI/bge-reranker-base"

    # Hybrid retrieval & reranking defaults (Phase 4+)
    VECTOR_TOP_K: int = 12
    BM25_TOP_K: int = 12
    RRF_K: int = 60
    RRF_TOP_K: int = 15
    RERANK_TOP_K: int = 6
    RERANK_MIN_SCORE: float = 0.05

    UPLOAD_DIR: str = "./storage/uploads"
    MAX_UPLOAD_SIZE_MB: int = 50

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value]
        return ["http://localhost:5173"]

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if "*" in self.CORS_ORIGINS:
            raise ValueError(
                "CORS_ORIGINS must list explicit origins when allow_credentials=True; "
                "'*' is disallowed."
            )
        if self.APP_ENV.lower() == "production" and (
            self.SECRET_KEY == DEV_DEFAULT_SECRET_KEY or "change-me" in self.SECRET_KEY.lower()
        ):
            raise ValueError(
                "SECRET_KEY must be replaced with a secure random value in production."
            )
        return self

    @property
    def sqlalchemy_database_url(self) -> str:
        """Return explicit DATABASE_URL or build a PostgreSQL psycopg URL."""
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
