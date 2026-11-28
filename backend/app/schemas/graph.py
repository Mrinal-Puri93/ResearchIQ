from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.rag import CitationItem, RetrievedEvidenceItem

EntityLabel = Literal[
    "Paper",
    "Author",
    "Algorithm",
    "Dataset",
    "ResearchTopic",
    "Methodology",
    "Limitation",
]

RelationshipType = Literal[
    "AUTHORED_BY",
    "USES_ALGORITHM",
    "USES_DATASET",
    "BELONGS_TO_TOPIC",
    "USES_METHODOLOGY",
    "IDENTIFIES_LIMITATION",
    "CITES",
    "EXTENDS",
]


# --- Internal LLM Structured Extraction Schema ---


class _LLMEntityLink(BaseModel):
    name: str
    description: str | None = None


class _LLMPaperRelation(BaseModel):
    target_title: str
    relation_type: Literal["CITES", "EXTENDS"]
    reason: str | None = None


class _LLMGraphExtractionPayload(BaseModel):
    authors: list[str] = Field(default_factory=list)
    algorithms: list[_LLMEntityLink] = Field(default_factory=list)
    datasets: list[_LLMEntityLink] = Field(default_factory=list)
    topics: list[_LLMEntityLink] = Field(default_factory=list)
    methodologies: list[_LLMEntityLink] = Field(default_factory=list)
    limitations: list[_LLMEntityLink] = Field(default_factory=list)
    related_papers: list[_LLMPaperRelation] = Field(default_factory=list)


# --- Validated Graph Domain & API Schemas ---


class GraphNode(BaseModel):
    node_id: str
    label: EntityLabel
    name: str
    canonical_key: str
    paper_id: int | None = None
    properties: dict[str, object] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    source_id: str
    target_id: str
    relation_type: RelationshipType
    properties: dict[str, object] = Field(default_factory=dict)


class GraphStatusResponse(BaseModel):
    mode: str
    connected: bool
    total_nodes: int
    total_edges: int
    node_counts_by_label: dict[str, int] = Field(default_factory=dict)
    error: str | None = None


class GraphExtractResponse(BaseModel):
    paper_id: int
    paper_title: str
    nodes_upserted: int
    edges_upserted: int
    entity_counts_by_label: dict[str, int] = Field(default_factory=dict)
    linked_paper_ids: list[int] = Field(default_factory=list)


class GraphViewResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class GraphNeighborPaper(BaseModel):
    paper_id: int
    title: str
    relation_type: str
    publication_year: int | None = None


class GraphNodeDetailResponse(BaseModel):
    node: GraphNode
    connected_papers: list[GraphNeighborPaper]
    neighbors: list[GraphNode]
    edges: list[GraphEdge]


class SharedEntityItem(BaseModel):
    node_id: str
    label: EntityLabel
    name: str
    paper_ids: list[int]
    paper_titles: list[str]


class GraphRAGRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    paper_ids: list[int] | None = None
    rerank_top_k: int = Field(default=6, ge=1, le=15)


class GraphPathSummary(BaseModel):
    source_name: str
    relation_type: str
    target_name: str
    target_label: str


class GraphRAGResponse(BaseModel):
    query: str
    answer: str
    insufficient_evidence: bool
    matched_entities: list[GraphNode]
    graph_paths: list[GraphPathSummary]
    graph_discovered_paper_ids: list[int]
    citations: list[CitationItem]
    evidence: list[RetrievedEvidenceItem]
