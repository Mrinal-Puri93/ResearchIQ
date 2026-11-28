from pydantic import BaseModel, Field


class EmbeddingIndexResponse(BaseModel):
    paper_id: int
    embedding_status: str
    embedding_model: str
    total_chunks: int
    newly_embedded: int
    skipped_unchanged: int
    indexed_chunks_count: int
    error: str | None = None


class EmbeddingStatusOverviewResponse(BaseModel):
    embedding_model: str
    qdrant_mode: str
    qdrant_collection: str
    qdrant_connected: bool
    collection_exists: bool
    vector_dimension: int | None = None
    points_count: int = 0
    total_papers: int
    indexed_papers: int
    total_chunks: int
    indexed_chunks: int
    error: str | None = None


class SemanticSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    paper_ids: list[int] | None = None
    section_name: str | None = None
    limit: int = Field(default=8, ge=1, le=50)


class SemanticSearchHitResponse(BaseModel):
    score: float
    paper_id: int
    chunk_id: str
    page_number: int
    section_name: str
    paper_title: str
    content: str


class SemanticSearchResponse(BaseModel):
    query: str
    embedding_model: str
    total_hits: int
    hits: list[SemanticSearchHitResponse]
