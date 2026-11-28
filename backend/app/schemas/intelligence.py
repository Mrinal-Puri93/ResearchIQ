from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.rag import CitationItem

ClaimType = Literal["empirical", "methodological", "theoretical", "limitation"]
ClaimSupportStatus = Literal["supported", "uncertain", "unsupported"]


class _LLMExtractedClaimItem(BaseModel):
    paper_id: int
    claim_text: str
    claim_type: ClaimType = "empirical"
    support_status: ClaimSupportStatus = "uncertain"
    confidence_score: float = Field(default=0.5, ge=0.0, le=1.0)
    rationale: str
    source_tags: list[str] = Field(default_factory=list)


class _LLMClaimsExtractionPayload(BaseModel):
    claims: list[_LLMExtractedClaimItem] = Field(default_factory=list)


class ClaimEvidencePassage(BaseModel):
    chunk_id: str
    paper_id: int
    paper_title: str
    page_number: int
    section_name: str
    snippet: str
    rerank_score: float | None = None
    verified: bool = True


class ClaimExtractRequest(BaseModel):
    paper_ids: list[int] | None = Field(default=None, min_length=1, max_length=10)
    focus_query: str | None = Field(default=None, max_length=500)


class PaperClaimResponse(BaseModel):
    id: int
    paper_id: int
    paper_title: str
    authors: str | None = None
    publication_year: int | None = None
    claim_text: str
    claim_type: ClaimType
    support_status: ClaimSupportStatus
    confidence_score: float
    rationale: str
    page_number: int | None = None
    section_name: str | None = None
    evidence_passages: list[ClaimEvidencePassage] = Field(default_factory=list)
    created_at: datetime


class ClaimsSummaryCounts(BaseModel):
    total: int
    supported: int
    uncertain: int
    unsupported: int


class ClaimsExplorerResponse(BaseModel):
    claims: list[PaperClaimResponse]
    summary: ClaimsSummaryCounts
    analyzed_paper_ids: list[int] = Field(default_factory=list)


ContradictionFindingType = Literal[
    "true_contradiction",
    "methodological_difference",
    "dataset_or_setting_variance",
]


class _LLMContradictionFinding(BaseModel):
    topic: str
    finding_type: ContradictionFindingType
    paper_a_id: int
    paper_a_claim: str
    paper_a_conditions: str
    paper_b_id: int
    paper_b_claim: str
    paper_b_conditions: str
    experimental_conditions_match: bool
    explanation: str
    source_tags: list[str] = Field(default_factory=list)


class _LLMContradictionPayload(BaseModel):
    summary: str
    findings: list[_LLMContradictionFinding] = Field(default_factory=list)


class ContradictionAnalyzeRequest(BaseModel):
    paper_ids: list[int] | None = Field(default=None, min_length=2, max_length=10)
    focus_topic: str | None = Field(default=None, max_length=500)


class ContradictionFindingItem(BaseModel):
    topic: str
    finding_type: ContradictionFindingType
    is_true_contradiction: bool
    paper_a_id: int
    paper_a_title: str
    paper_a_claim: str
    paper_a_conditions: str
    paper_b_id: int
    paper_b_title: str
    paper_b_claim: str
    paper_b_conditions: str
    experimental_conditions_match: bool
    explanation: str
    citations: list[CitationItem] = Field(default_factory=list)


class ContradictionAnalysisResponse(BaseModel):
    id: int
    focus_topic: str | None = None
    paper_ids: list[int]
    summary: str
    true_contradictions_count: int
    conditional_differences_count: int
    findings: list[ContradictionFindingItem]
    citations: list[CitationItem] = Field(default_factory=list)
    created_at: datetime


TopicTrendType = Literal["emerging", "growing", "established"]


class TimelinePaperItem(BaseModel):
    paper_id: int
    title: str
    authors: str | None = None
    publication_year: int | None = None
    venue: str | None = None
    doi: str | None = None
    status: str
    graph_node_id: str
    graph_degree: int
    incoming_links: int
    importance_score: float
    is_landmark: bool
    topics: list[str] = Field(default_factory=list)
    algorithms: list[str] = Field(default_factory=list)
    datasets: list[str] = Field(default_factory=list)


class TimelineYearBucket(BaseModel):
    year: int | None = None
    label: str
    paper_count: int
    topics: list[str] = Field(default_factory=list)
    algorithms: list[str] = Field(default_factory=list)
    papers: list[TimelinePaperItem] = Field(default_factory=list)


class EmergingTopicItem(BaseModel):
    topic: str
    trend: TopicTrendType
    paper_count: int
    first_year: int | None = None
    latest_year: int | None = None
    recent_share: float
    paper_ids: list[int] = Field(default_factory=list)
    graph_node_id: str | None = None


class TimelineChartPoint(BaseModel):
    year_label: str
    papers_count: int
    topics_count: int
    methods_count: int


class ResearchTimelineResponse(BaseModel):
    total_papers: int
    dated_papers_count: int
    undated_papers_count: int
    min_year: int | None = None
    max_year: int | None = None
    year_groups: list[TimelineYearBucket] = Field(default_factory=list)
    key_papers: list[TimelinePaperItem] = Field(default_factory=list)
    emerging_topics: list[EmergingTopicItem] = Field(default_factory=list)
    yearly_series: list[TimelineChartPoint] = Field(default_factory=list)


ReproducibilityLevel = Literal["high", "moderate", "low"]


class _LLMReproducibilityItem(BaseModel):
    paper_id: int
    datasets: list[str] = Field(default_factory=list)
    model_configs: list[str] = Field(default_factory=list)
    hyperparameters: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    experimental_settings: list[str] = Field(default_factory=list)
    missing_details: list[str] = Field(default_factory=list)
    code_available: bool = False
    code_reference: str | None = None
    dataset_links_referenced: bool = False
    dataset_reference: str | None = None
    summary: str
    source_tags: list[str] = Field(default_factory=list)


class _LLMReproducibilityPayload(BaseModel):
    reports: list[_LLMReproducibilityItem] = Field(default_factory=list)


class ReproducibilityAnalyzeRequest(BaseModel):
    paper_ids: list[int] | None = Field(default=None, min_length=1, max_length=10)


class ReproducibilityReportResponse(BaseModel):
    id: int
    paper_id: int
    paper_title: str
    authors: str | None = None
    publication_year: int | None = None
    reproducibility_score: float
    reproducibility_level: ReproducibilityLevel
    datasets: list[str] = Field(default_factory=list)
    model_configs: list[str] = Field(default_factory=list)
    hyperparameters: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    experimental_settings: list[str] = Field(default_factory=list)
    missing_details: list[str] = Field(default_factory=list)
    code_available: bool
    code_reference: str | None = None
    dataset_links_referenced: bool
    dataset_reference: str | None = None
    summary: str
    citations: list[CitationItem] = Field(default_factory=list)
    created_at: datetime
