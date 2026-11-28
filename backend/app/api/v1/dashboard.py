from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import desc, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession, WorkspaceUser
from app.core.logging import get_logger
from app.models.agent_run import AgentWorkflowRun
from app.models.paper import DocumentChunk, EmbeddingStatus, Paper, PaperStatus
from app.models.query_log import QueryLog
from app.schemas.dashboard import (
    ActivityDayPoint,
    DashboardSummaryResponse,
    RecentPaperSummary,
    RecentQuerySummary,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
logger = get_logger(__name__)


def _build_seven_day_series(
    papers_dates: list[datetime],
    query_dates: list[datetime],
) -> list[ActivityDayPoint]:
    today = datetime.now(UTC).date()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    upload_counts: dict[str, int] = {}
    query_counts: dict[str, int] = {}

    for dt in papers_dates:
        key = dt.date().isoformat()
        upload_counts[key] = upload_counts.get(key, 0) + 1
    for dt in query_dates:
        key = dt.date().isoformat()
        query_counts[key] = query_counts.get(key, 0) + 1

    return [
        ActivityDayPoint(
            date=d.isoformat(),
            day=d.strftime("%a"),
            uploads=upload_counts.get(d.isoformat(), 0),
            queries=query_counts.get(d.isoformat(), 0),
        )
        for d in days
    ]


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Fetch real database counts and 7-day activity for the dashboard",
)
def get_dashboard_summary(
    db: DbSession,
    user: WorkspaceUser,
) -> DashboardSummaryResponse:
    """Return live aggregate metrics and activity series from PostgreSQL."""
    try:
        total_papers = (
            db.scalar(select(func.count(Paper.id)).where(Paper.user_id == user.id)) or 0
        )
        processed_papers = (
            db.scalar(
                select(func.count(Paper.id)).where(
                    Paper.user_id == user.id,
                    Paper.status == PaperStatus.PROCESSED.value,
                )
            )
            or 0
        )
        pending_papers = (
            db.scalar(
                select(func.count(Paper.id)).where(
                    Paper.user_id == user.id,
                    Paper.status.in_([PaperStatus.UPLOADED.value, PaperStatus.PROCESSING.value]),
                )
            )
            or 0
        )
        indexed_papers = (
            db.scalar(
                select(func.count(Paper.id)).where(
                    Paper.user_id == user.id,
                    Paper.embedding_status == EmbeddingStatus.INDEXED.value,
                )
            )
            or 0
        )
        indexed_chunks = (
            db.scalar(
                select(func.count(DocumentChunk.id))
                .join(Paper, DocumentChunk.paper_id == Paper.id)
                .where(Paper.user_id == user.id, DocumentChunk.is_indexed.is_(True))
            )
            or 0
        )
        total_queries = (
            db.scalar(select(func.count(QueryLog.id)).where(QueryLog.user_id == user.id)) or 0
        )
        total_agent_runs = (
            db.scalar(
                select(func.count(AgentWorkflowRun.id)).where(AgentWorkflowRun.user_id == user.id)
            )
            or 0
        )

        window_start = datetime.now(UTC) - timedelta(days=7)
        paper_dates = list(
            db.scalars(
                select(Paper.created_at).where(
                    Paper.user_id == user.id,
                    Paper.created_at >= window_start,
                )
            ).all()
        )
        query_dates = list(
            db.scalars(
                select(QueryLog.created_at).where(
                    QueryLog.user_id == user.id,
                    QueryLog.created_at >= window_start,
                )
            ).all()
        )

        recent_papers = db.scalars(
            select(Paper)
            .where(Paper.user_id == user.id)
            .order_by(desc(Paper.created_at))
            .limit(5)
        ).all()
        recent_queries = db.scalars(
            select(QueryLog)
            .where(QueryLog.user_id == user.id)
            .order_by(desc(QueryLog.created_at))
            .limit(5)
        ).all()

        return DashboardSummaryResponse(
            database_connected=True,
            total_papers=total_papers,
            processed_papers=processed_papers,
            pending_papers=pending_papers,
            indexed_papers=indexed_papers,
            indexed_chunks=indexed_chunks,
            total_queries=total_queries,
            total_agent_runs=total_agent_runs,
            activity_series=_build_seven_day_series(paper_dates, query_dates),
            recent_uploads=[
                RecentPaperSummary(
                    id=paper.id,
                    title=paper.title,
                    authors=paper.authors,
                    publication_year=paper.publication_year,
                    status=paper.status,
                    embedding_status=paper.embedding_status,
                    page_count=paper.page_count,
                    created_at=paper.created_at,
                )
                for paper in recent_papers
            ],
            recent_queries=[
                RecentQuerySummary(
                    id=item.id,
                    query_text=item.query_text,
                    mode=item.mode,
                    latency_ms=item.latency_ms,
                    created_at=item.created_at,
                )
                for item in recent_queries
            ],
        )
    except SQLAlchemyError as exc:
        logger.warning("dashboard_summary_db_unavailable", error=str(exc))
        return DashboardSummaryResponse(
            database_connected=False,
            total_papers=0,
            processed_papers=0,
            pending_papers=0,
            indexed_papers=0,
            indexed_chunks=0,
            total_queries=0,
            total_agent_runs=0,
            activity_series=_build_seven_day_series([], []),
            recent_uploads=[],
            recent_queries=[],
        )
