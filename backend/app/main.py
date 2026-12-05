import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.rate_limit import RateLimitMiddleware
from app.db.base import Base
from app.db.session import check_database_connection, get_engine
from app.embeddings.qdrant_store import get_qdrant_manager
from app.models import research_intelligence as _ri_models  # noqa: F401
from app.models import workspace as _ws_models  # noqa: F401

settings = get_settings()
configure_logging(
    log_level=settings.LOG_LEVEL,
    json_logs=settings.APP_ENV.lower() == "production",
)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Startup and shutdown hooks for ResearchIQ."""
    db_connected, db_error = check_database_connection()
    if db_connected:
        Base.metadata.create_all(bind=get_engine(), checkfirst=True)
        logger.info("startup_database_connected", app_name=settings.APP_NAME)
    else:
        logger.warning(
            "startup_database_unavailable",
            app_name=settings.APP_NAME,
            error=db_error,
            hint=(
                "Start PostgreSQL (e.g., docker compose up -d postgres) "
                "and run python -m app.db.init_db"
            ),
        )

    try:
        get_qdrant_manager().initialize()
    except Exception as exc:
        logger.warning("startup_qdrant_unavailable", error=str(exc))

    try:
        yield
    finally:
        get_qdrant_manager().close()
        logger.info("shutdown_complete", app_name=settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    is_prod = settings.APP_ENV.lower() == "production"
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Production-grade AI Research Paper Intelligence Platform",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )
    app.add_middleware(RateLimitMiddleware)

    @app.middleware("http")
    async def security_and_logging_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/", tags=["Root"])
    def root() -> dict[str, str | None]:
        return {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": None if is_prod else "/docs",
            "health": f"{settings.API_V1_PREFIX}/health",
        }

    return app


app = create_app()
