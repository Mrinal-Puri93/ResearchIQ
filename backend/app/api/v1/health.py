from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.db.session import check_database_connection, get_engine
from app.embeddings.qdrant_store import get_qdrant_manager
from app.schemas.health import ConfigReadiness, DatabaseHealth, HealthResponse, QdrantHealth

router = APIRouter(prefix="/health", tags=["Health"])


def _build_health_payload() -> tuple[HealthResponse, bool]:
    settings = get_settings()
    engine = get_engine()
    connected, error = check_database_connection(engine)
    qdrant_status = get_qdrant_manager().health_check()
    qdrant_host = (
        settings.QDRANT_URL.strip()
        or f"{settings.QDRANT_HOST}:{settings.QDRANT_PORT}"
    )

    payload = HealthResponse(
        status="ok" if connected else "degraded",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        database=DatabaseHealth(
            connected=connected,
            dialect=engine.dialect.name,
            error=error,
        ),
        readiness=ConfigReadiness(
            gemini_configured=bool(settings.GEMINI_API_KEY.strip()),
            gemini_model=settings.GEMINI_MODEL,
            gemini_fallback_model=settings.GEMINI_FALLBACK_MODEL.strip() or None,
            embedding_model=settings.EMBEDDING_MODEL,
            reranker_model=settings.RERANKER_MODEL,
            qdrant_mode=settings.QDRANT_MODE,
            qdrant_host=qdrant_host,
            neo4j_mode=settings.NEO4J_MODE,
            neo4j_uri=settings.NEO4J_URI,
        ),
        qdrant=QdrantHealth(
            connected=qdrant_status.connected,
            mode=settings.QDRANT_MODE,
            collection_name=settings.QDRANT_COLLECTION,
            collection_exists=qdrant_status.collection_exists,
            vector_dimension=qdrant_status.vector_dimension,
            points_count=qdrant_status.points_count,
            error=qdrant_status.error,
        ),
    )
    return payload, connected


@router.get("", response_model=HealthResponse, summary="Application and database health check")
def health_check() -> HealthResponse:
    payload, _ = _build_health_payload()
    return payload


@router.get(
    "/db",
    response_model=HealthResponse,
    summary="Strict database readiness probe (503 when database unreachable)",
)
def database_health_check(response: Response) -> HealthResponse:
    payload, connected = _build_health_payload()
    if not connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return payload
