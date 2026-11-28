from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ArchitectureMode = Literal["vector_only", "hybrid", "hybrid_reranked"]


class BenchmarkCaseInput(BaseModel):
    case_id: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=3, max_length=1000)
    ground_truth_answer: str = Field(min_length=3, max_length=4000)
    expected_paper_id: int | None = None
    expected_paper_title: str | None = None
    expected_pages: list[int] = Field(default_factory=list)
    expected_section: str | None = None
    expected_keywords: list[str] = Field(default_factory=list)


class EvaluationRunRequest(BaseModel):
    name: str = Field(default="ResearchIQ Benchmark", min_length=2, max_length=200)
    architectures: list[ArchitectureMode] = Field(
        default_factory=lambda: ["vector_only", "hybrid", "hybrid_reranked"],
        min_length=1,
    )
    top_k: int = Field(default=5, ge=1, le=15)
    run_ragas: bool = True
    cases: list[BenchmarkCaseInput] | None = None


class RetrievalMetrics(BaseModel):
    recall_at_k: float
    precision_at_k: float
    mrr: float
    avg_retrieval_latency_ms: float
    p95_retrieval_latency_ms: float


class CitationMetrics(BaseModel):
    citation_correctness: float
    evidence_coverage: float
    page_reference_accuracy: float
    evaluation_mode: Literal["llm_grounded", "retrieval_provenance"]


class RAGASMetrics(BaseModel):
    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_precision: float | None = None
    context_recall: float | None = None
    status: str
    error: str | None = None


class EvaluationCaseTrace(BaseModel):
    case_id: str
    question: str
    retrieved_count: int
    relevant_found_count: int
    first_relevant_rank: int | None = None
    recall_at_k: float
    precision_at_k: float
    reciprocal_rank: float
    retrieval_latency_ms: float
    total_latency_ms: float
    citation_correctness: float
    evidence_coverage: float
    page_reference_accuracy: float
    top_hit_title: str | None = None
    top_hit_page: int | None = None
    generated_answer_preview: str | None = None


class ArchitectureBenchmarkResult(BaseModel):
    architecture: ArchitectureMode
    label: str
    retrieval: RetrievalMetrics
    citation: CitationMetrics
    ragas: RAGASMetrics
    avg_response_latency_ms: float
    case_traces: list[EvaluationCaseTrace]


class EvaluationRunResponse(BaseModel):
    id: int
    name: str
    top_k: int
    total_cases: int
    architectures: list[ArchitectureMode]
    ragas_status: str
    results: list[ArchitectureBenchmarkResult]
    notes: str | None = None
    created_at: datetime


class EvaluationHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    top_k: int
    total_cases: int
    architectures_json: list[str]
    ragas_status: str
    results_json: list[dict[str, object]]
    notes: str | None = None
    created_at: datetime
