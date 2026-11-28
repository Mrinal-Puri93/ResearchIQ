from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PaperSectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    section_name: str
    section_order: int
    page_start: int | None = None
    page_end: int | None = None
    char_count: int
    content_preview: str | None = None


class DocumentChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    paper_id: int
    chunk_id: str
    chunk_index: int
    page_number: int
    section_name: str
    content: str
    char_count: int
    token_count: int
    qdrant_point_id: str | None = None
    embedding_model: str | None = None
    is_indexed: bool = False
    metadata_json: dict[str, object] | None = None


class PaperProcessingStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stage: str
    status: str
    progress_percent: int
    message: str | None = None
    created_at: datetime


class PaperListItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    authors: str | None = None
    publication_year: int | None = None
    doi: str | None = None
    keywords: list[str] | None = None
    file_name: str
    file_size_bytes: int
    page_count: int | None = None
    extraction_engine: str | None = None
    status: str
    embedding_status: str = "pending"
    embedding_model: str | None = None
    indexed_chunks_count: int = 0
    embedding_error: str | None = None
    chunk_count: int = 0
    section_count: int = 0
    created_at: datetime


class PaperDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    authors: str | None = None
    abstract: str | None = None
    publication_year: int | None = None
    venue: str | None = None
    doi: str | None = None
    keywords: list[str] | None = None
    references: list[str] | None = None
    file_name: str
    file_hash: str
    file_size_bytes: int
    page_count: int | None = None
    extraction_engine: str | None = None
    status: str
    error_message: str | None = None
    embedding_status: str = "pending"
    embedding_model: str | None = None
    indexed_chunks_count: int = 0
    embedding_error: str | None = None
    created_at: datetime
    updated_at: datetime
    sections: list[PaperSectionResponse]
    chunks: list[DocumentChunkResponse]
    processing_events: list[PaperProcessingStatusResponse]


class PaperChunkPageResponse(BaseModel):
    paper_id: int
    total_chunks: int
    items: list[DocumentChunkResponse]
