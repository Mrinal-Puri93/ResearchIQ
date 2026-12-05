from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
DEV_DEFAULT_SECRET_KEY = "dev-insecure-secret-key-change-before-production"
_WEAK_SECRET_MARKERS = (
    "dev-insecure",
    "change-me",
    "replace-with",
    "secret-key-docker",
    "example",
    "your-secret",
)
_WEAK_PASSWORDS = {
    "",
    "password",
    "postgres",
    "neo4j",
    "changeme",
    "change-me",
    "researchiq_dev_password",
    "researchiq_neo4j_password",
}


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
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "https://researchiq-six.vercel.app",
        ]
    )
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = Field(default=180, ge=1)
    RATE_LIMIT_AI_REQUESTS_PER_MINUTE: int = Field(default=40, ge=1)
    RATE_LIMIT_AUTH_REQUESTS_PER_MINUTE: int = Field(default=30, ge=1)

    # PostgreSQL / SQLAlchemy
    POSTGRES_USER: str = "researchiq"
    POSTGRES_PASSWORD: str = ""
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
        if not self.CORS_ORIGINS or "*" in self.CORS_ORIGINS:
            raise ValueError(
                "CORS_ORIGINS must list explicit origins when allow_credentials=True; "
                "'*' and empty lists are disallowed."
            )
        for origin in self.CORS_ORIGINS:
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(
                    f"CORS_ORIGINS entries must start with http:// or https:// (got {origin!r})."
                )

        if self.APP_ENV.lower() == "production":
            if self.DEBUG:
                raise ValueError("DEBUG must be false when APP_ENV=production.")
            if not self.REQUIRE_AUTH:
                raise ValueError("REQUIRE_AUTH must be true when APP_ENV=production.")

            secret = self.SECRET_KEY.strip()
            secret_lower = secret.lower()
            if (
                len(secret) < 32
                or secret == DEV_DEFAULT_SECRET_KEY
                or any(marker in secret_lower for marker in _WEAK_SECRET_MARKERS)
            ):
                raise ValueError(
                    "SECRET_KEY must be a unique random string of at least "
                    "32 characters in production."
                )

            db_url = self.sqlalchemy_database_url
            if db_url.lower().startswith("postgresql"):
                db_password = (
                    (urlsplit(self.DATABASE_URL).password or "")
                    if self.DATABASE_URL
                    else self.POSTGRES_PASSWORD
                ).strip()
                if (
                    len(db_password) < 12
                    or db_password.lower() in _WEAK_PASSWORDS
                    or "change-me" in db_password.lower()
                    or "replace-with" in db_password.lower()
                ):
                    raise ValueError(
                        "PostgreSQL password must be at least 12 characters and "
                        "non-default in production."
                    )

            if self.NEO4J_MODE.lower() == "server":
                neo4j_pw = self.NEO4J_PASSWORD.strip()
                if (
                    len(neo4j_pw) < 12
                    or neo4j_pw.lower() in _WEAK_PASSWORDS
                    or "change-me" in neo4j_pw.lower()
                    or "replace-with" in neo4j_pw.lower()
                ):
                    raise ValueError(
                        "NEO4J_PASSWORD must be at least 12 characters and "
                        "non-default when NEO4J_MODE=server in production."
                    )

            gemini_key = self.GEMINI_API_KEY.strip()
            if (
                not gemini_key
                or "change-me" in gemini_key.lower()
                or "replace-with" in gemini_key.lower()
                or gemini_key.lower().startswith("your-")
            ):
                raise ValueError("GEMINI_API_KEY must be configured in production.")

        return self

    @property
    def sqlalchemy_database_url(self) -> str:
        """Return explicit DATABASE_URL or build a PostgreSQL psycopg URL."""
        if self.DATABASE_URL:
            return normalize_database_url(self.DATABASE_URL)
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


def normalize_database_url(url: str) -> str:
    """Normalize PostgreSQL URLs to use the installed psycopg v3 driver."""
    stripped = url.strip()
    if stripped.startswith("postgres://"):
        return "postgresql+psycopg://" + stripped[len("postgres://") :]
    if stripped.startswith("postgresql://"):
        return "postgresql+psycopg://" + stripped[len("postgresql://") :]
    return stripped


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
