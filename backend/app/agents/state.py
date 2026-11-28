from typing import Any, TypedDict

from app.schemas.agents import AgentTaskType, RoutedAgentType
from app.schemas.rag import CitationItem, RetrievedEvidenceItem


class ResearchAgentState(TypedDict, total=False):
    """Shared LangGraph state flowing from query router through specialized agent nodes."""

    user_id: int
    task_type: AgentTaskType
    routed_agent: RoutedAgentType
    routing_reason: str
    query: str
    paper_ids: list[int]
    topic: str | None
    conversation_id: int | None
    evidence: list[RetrievedEvidenceItem]
    citations: list[CitationItem]
    qa_result: dict[str, Any] | None
    comparison_result: dict[str, Any] | None
    literature_review_result: dict[str, Any] | None
    research_gap_result: dict[str, Any] | None
    status: str
    error: str | None
    error_code: str | None
    error_status: int | None
