from pydantic import BaseModel


class DatabaseHealth(BaseModel):
    connected: bool
    dialect: str
    error: str | None = None


class QdrantHealth(BaseModel):
    connected: bool
    mode: str
    collection_name: str
    collection_exists: bool = False
    vector_dimension: int | None = None
    points_count: int = 0
    error: str | None = None


class ConfigReadiness(BaseModel):
    gemini_configured: bool
    gemini_model: str
    gemini_fallback_model: str | None = None
    embedding_model: str
    reranker_model: str
    qdrant_mode: str
    qdrant_host: str
    neo4j_mode: str
    neo4j_uri: str


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    database: DatabaseHealth
    readiness: ConfigReadiness
    qdrant: QdrantHealth | None = None
