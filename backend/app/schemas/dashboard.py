from datetime import datetime

from pydantic import BaseModel, Field


class RecentPaperSummary(BaseModel):
    id: int
    title: str
    authors: str | None = None
    publication_year: int | None = None
    status: str
    embedding_status: str = "pending"
    page_count: int | None = None
    created_at: datetime


class RecentQuerySummary(BaseModel):
    id: int
    query_text: str
    mode: str
    latency_ms: int | None = None
    created_at: datetime


class ActivityDayPoint(BaseModel):
    date: str
    day: str
    uploads: int
    queries: int


class DashboardSummaryResponse(BaseModel):
    database_connected: bool
    total_papers: int
    processed_papers: int
    pending_papers: int
    indexed_papers: int = 0
    indexed_chunks: int = 0
    total_queries: int
    total_agent_runs: int = 0
    activity_series: list[ActivityDayPoint] = Field(default_factory=list)
    recent_uploads: list[RecentPaperSummary]
    recent_queries: list[RecentQuerySummary]
