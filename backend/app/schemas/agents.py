from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rag import CitationItem, RetrievedEvidenceItem

AgentTaskType = Literal["auto", "qa", "compare", "literature_review", "research_gaps"]
RoutedAgentType = Literal["qa", "compare", "literature_review", "research_gaps"]

DEFAULT_CORPUS_SCOPE_DISCLAIMER = (
    "Scope notice: Findings below are derived strictly from the uploaded papers in this "
    "workspace and do not establish global novelty across all published literature."
)


# --- Internal LLM Structured Extraction Schemas (validated + enriched with citations) ---


class _LLMPaperComparisonItem(BaseModel):
    paper_id: int
    objectives: str
    objectives_source_tags: list[str] = Field(default_factory=list)
    methodology: str
    methodology_source_tags: list[str] = Field(default_factory=list)
    algorithms: list[str] = Field(default_factory=list)
    algorithms_source_tags: list[str] = Field(default_factory=list)
    datasets: list[str] = Field(default_factory=list)
    datasets_source_tags: list[str] = Field(default_factory=list)
    evaluation_metrics: list[str] = Field(default_factory=list)
    metrics_source_tags: list[str] = Field(default_factory=list)
    results: str
    results_source_tags: list[str] = Field(default_factory=list)
    limitations: str
    limitations_source_tags: list[str] = Field(default_factory=list)
    source_tags: list[str] = Field(default_factory=list)


class _LLMComparisonPayload(BaseModel):
    papers: list[_LLMPaperComparisonItem]
    cross_paper_synthesis: str


class _LLMTopicTheme(BaseModel):
    theme_name: str
    description: str
    paper_ids: list[int]
    key_findings: str
    source_tags: list[str] = Field(default_factory=list)


class _LLMLiteratureReviewPayload(BaseModel):
    topic: str
    executive_summary: str
    topic_groups: list[_LLMTopicTheme]
    approach_comparison: str
    research_evolution: str
    full_review_markdown: str


class _LLMExplicitLimitation(BaseModel):
    cluster_theme: str
    description: str
    supporting_paper_ids: list[int]
    source_tags: list[str] = Field(default_factory=list)


class _LLMObservedPattern(BaseModel):
    pattern_title: str
    pattern_type: Literal[
        "underexplored_combination",
        "conflicting_finding",
        "methodological_concentration",
    ]
    description: str
    supporting_paper_ids: list[int]
    source_tags: list[str] = Field(default_factory=list)


class _LLMHypotheticalOpportunity(BaseModel):
    opportunity_title: str
    rationale: str
    grounded_in_limitation_themes: list[str]
    proposed_direction: str
    source_tags: list[str] = Field(default_factory=list)


class _LLMResearchGapPayload(BaseModel):
    explicit_limitations: list[_LLMExplicitLimitation]
    observed_cross_paper_patterns: list[_LLMObservedPattern]
    hypothetical_opportunities: list[_LLMHypotheticalOpportunity]


# --- Public API Response Schemas ---


class PaperComparisonEntry(BaseModel):
    paper_id: int
    paper_title: str
    authors: str | None = None
    publication_year: int | None = None
    objectives: str
    methodology: str
    algorithms: list[str] = Field(default_factory=list)
    datasets: list[str] = Field(default_factory=list)
    evaluation_metrics: list[str] = Field(default_factory=list)
    results: str
    limitations: str
    citations: list[CitationItem] = Field(default_factory=list)
    dimension_citations: dict[str, list[CitationItem]] = Field(default_factory=dict)


class ComparisonMatrixRow(BaseModel):
    dimension: str
    values_by_paper: dict[str, str]
    citations_by_paper: dict[str, list[CitationItem]] = Field(default_factory=dict)


class PaperComparisonResult(BaseModel):
    papers: list[PaperComparisonEntry]
    comparison_matrix: list[ComparisonMatrixRow]
    cross_paper_synthesis: str
    citations: list[CitationItem] = Field(default_factory=list)


class TopicThemeGroup(BaseModel):
    theme_name: str
    description: str
    paper_ids: list[int]
    paper_titles: list[str]
    key_findings: str
    citations: list[CitationItem] = Field(default_factory=list)


class LiteratureReviewResult(BaseModel):
    topic: str
    executive_summary: str
    topic_groups: list[TopicThemeGroup]
    approach_comparison: str
    research_evolution: str
    full_review_markdown: str
    citations: list[CitationItem] = Field(default_factory=list)


class ExplicitLimitationCluster(BaseModel):
    cluster_theme: str
    description: str
    supporting_paper_ids: list[int]
    citations: list[CitationItem] = Field(default_factory=list)


class ObservedPatternItem(BaseModel):
    pattern_title: str
    pattern_type: Literal[
        "underexplored_combination",
        "conflicting_finding",
        "methodological_concentration",
    ]
    description: str
    supporting_paper_ids: list[int]
    citations: list[CitationItem] = Field(default_factory=list)


class HypotheticalOpportunityItem(BaseModel):
    opportunity_title: str
    rationale: str
    grounded_in_limitation_themes: list[str]
    proposed_direction: str
    corpus_scoped_caveat: str = DEFAULT_CORPUS_SCOPE_DISCLAIMER
    citations: list[CitationItem] = Field(default_factory=list)


class ResearchGapResult(BaseModel):
    scope_disclaimer: str = DEFAULT_CORPUS_SCOPE_DISCLAIMER
    explicit_limitations: list[ExplicitLimitationCluster]
    observed_cross_paper_patterns: list[ObservedPatternItem]
    hypothetical_opportunities: list[HypotheticalOpportunityItem]
    citations: list[CitationItem] = Field(default_factory=list)


class ResearchQAResult(BaseModel):
    answer: str
    insufficient_evidence: bool
    citations: list[CitationItem] = Field(default_factory=list)


class ComparePapersRequest(BaseModel):
    paper_ids: list[int] = Field(min_length=2, max_length=10)
    focus_question: str | None = Field(default=None, max_length=1000)


class LiteratureReviewRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    paper_ids: list[int] | None = Field(default=None, min_length=2, max_length=10)


class ResearchGapRequest(BaseModel):
    paper_ids: list[int] | None = Field(default=None, min_length=2, max_length=10)
    focus_topic: str | None = Field(default=None, max_length=500)


class AgentWorkflowRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    task_type: AgentTaskType = "auto"
    paper_ids: list[int] | None = Field(default=None, max_length=10)
    topic: str | None = Field(default=None, max_length=500)


class AgentWorkflowResponse(BaseModel):
    run_id: int
    task_type: AgentTaskType
    routed_agent: RoutedAgentType
    routing_reason: str
    status: str
    paper_ids: list[int]
    latency_ms: int
    qa_result: ResearchQAResult | None = None
    comparison_result: PaperComparisonResult | None = None
    literature_review_result: LiteratureReviewResult | None = None
    research_gap_result: ResearchGapResult | None = None
    citations: list[CitationItem] = Field(default_factory=list)
    evidence: list[RetrievedEvidenceItem] = Field(default_factory=list)


class AgentRunSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_type: str
    routed_agent: str
    query: str
    paper_ids_json: list[int]
    status: str
    result_json: dict[str, object] | None = None
    latency_ms: int | None = None
    created_at: datetime
