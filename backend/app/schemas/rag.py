from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RetrievedEvidenceItem(BaseModel):
    chunk_id: str
    paper_id: int
    paper_title: str
    authors: str | None = None
    page_number: int
    section_name: str
    content: str
    vector_score: float | None = None
    bm25_score: float | None = None
    rrf_score: float
    rerank_score: float | None = None


class CitationItem(BaseModel):
    source_label: str
    paper_id: int
    paper_title: str
    authors: str | None = None
    page_number: int
    section_name: str
    chunk_id: str
    snippet: str
    rerank_score: float | None = None
    verified: bool = True


class PipelineTrace(BaseModel):
    original_query: str
    preprocessed_query: str
    rewritten_query: str
    vector_hits_count: int
    bm25_hits_count: int
    fused_candidates_count: int
    reranked_count: int
    model_used: str | None = None
    unverified_citations_stripped: list[str] = Field(default_factory=list)
    latency_ms: int


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    paper_ids: list[int] | None = None
    section_name: str | None = None
    vector_top_k: int | None = Field(default=None, ge=1, le=50)
    bm25_top_k: int | None = Field(default=None, ge=1, le=50)
    rerank_top_k: int | None = Field(default=None, ge=1, le=20)
    use_reranker: bool = True


class RetrieveResponse(BaseModel):
    original_query: str
    preprocessed_query: str
    rewritten_query: str
    vector_hits_count: int
    bm25_hits_count: int
    fused_candidates_count: int
    items: list[RetrievedEvidenceItem]


class RAGQueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    conversation_id: int | None = None
    paper_ids: list[int] | None = None
    section_name: str | None = None
    vector_top_k: int | None = Field(default=None, ge=1, le=50)
    bm25_top_k: int | None = Field(default=None, ge=1, le=50)
    rerank_top_k: int | None = Field(default=None, ge=1, le=20)


class RAGQueryResponse(BaseModel):
    conversation_id: int
    message_id: int
    answer: str
    insufficient_evidence: bool
    citations: list[CitationItem]
    evidence: list[RetrievedEvidenceItem]
    trace: PipelineTrace


class ResearchMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: str
    content: str
    insufficient_evidence: bool
    citations_json: list[CitationItem] | None = None
    evidence_json: list[RetrievedEvidenceItem] | None = None
    pipeline_trace_json: PipelineTrace | None = None
    latency_ms: int | None = None
    created_at: datetime


class ConversationSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    paper_ids_json: list[int] | None = None
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    paper_ids_json: list[int] | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[ResearchMessageResponse]
