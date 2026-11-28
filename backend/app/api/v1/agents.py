from typing import Literal

from fastapi import APIRouter, Query, Response

from app.agents.matrix_export import build_comparison_matrix_csv, build_comparison_matrix_pdf
from app.agents.workflow import AgentOrchestratorService
from app.api.deps import DbSession, WorkspaceUser
from app.schemas.agents import (
    AgentRunSummaryResponse,
    AgentWorkflowRequest,
    AgentWorkflowResponse,
    ComparePapersRequest,
    LiteratureReviewRequest,
    ResearchGapRequest,
)

router = APIRouter(prefix="/agents", tags=["Multi-Agent Research Intelligence"])


@router.post(
    "/run",
    response_model=AgentWorkflowResponse,
    summary="Execute unified LangGraph research workflow with automatic query routing",
)
def run_agent_workflow(
    payload: AgentWorkflowRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> AgentWorkflowResponse:
    service = AgentOrchestratorService(db=db)
    return service.run_from_request(user_id=user.id, payload=payload)


@router.post(
    "/compare",
    response_model=AgentWorkflowResponse,
    summary="Compare 2-10 papers across objectives, methods, datasets, metrics, and results",
)
def compare_papers(
    payload: ComparePapersRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> AgentWorkflowResponse:
    service = AgentOrchestratorService(db=db)
    query = (
        payload.focus_question
        or "Compare methodologies, datasets, metrics, results, and limitations."
    )
    return service.run_workflow(
        user_id=user.id,
        query=query,
        task_type="compare",
        paper_ids=payload.paper_ids,
    )


@router.post(
    "/literature-review",
    response_model=AgentWorkflowResponse,
    summary="Generate a topic-grouped structured literature review with verified citations",
)
def generate_literature_review(
    payload: LiteratureReviewRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> AgentWorkflowResponse:
    service = AgentOrchestratorService(db=db)
    return service.run_workflow(
        user_id=user.id,
        query=f"Generate a structured literature review on: {payload.topic}",
        task_type="literature_review",
        paper_ids=payload.paper_ids,
        topic=payload.topic,
    )


@router.post(
    "/research-gaps",
    response_model=AgentWorkflowResponse,
    summary="Analyze explicit limitations, cross-paper patterns, and corpus-scoped opportunities",
)
def analyze_research_gaps(
    payload: ResearchGapRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> AgentWorkflowResponse:
    service = AgentOrchestratorService(db=db)
    query = (
        f"Analyze limitations, contradictions, and research gaps around: {payload.focus_topic}"
        if payload.focus_topic
        else "Analyze explicit limitations, cross-paper patterns, and research opportunities."
    )
    return service.run_workflow(
        user_id=user.id,
        query=query,
        task_type="research_gaps",
        paper_ids=payload.paper_ids,
        topic=payload.focus_topic,
    )


@router.get(
    "/runs",
    response_model=list[AgentRunSummaryResponse],
    summary="List persisted multi-agent workflow runs",
)
def list_agent_runs(
    db: DbSession,
    user: WorkspaceUser,
    routed_agent: str | None = Query(default=None),
) -> list[AgentRunSummaryResponse]:
    service = AgentOrchestratorService(db=db)
    return service.list_runs(user_id=user.id, routed_agent=routed_agent)


@router.get(
    "/compare/{run_id}/export",
    summary="Export a persisted Literature Review Matrix as CSV or PDF",
)
def export_comparison_matrix(
    run_id: int,
    db: DbSession,
    user: WorkspaceUser,
    format: Literal["csv", "pdf"] = Query(default="csv"),
) -> Response:
    service = AgentOrchestratorService(db=db)
    run_row, result = service.get_comparison_run(user_id=user.id, run_id=run_id)
    if format == "pdf":
        content = build_comparison_matrix_pdf(result, focus_query=run_row.query)
        return Response(
            content=content,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="researchiq-matrix-{run_id}.pdf"'
            },
        )
    content = build_comparison_matrix_csv(result, focus_query=run_row.query)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="researchiq-matrix-{run_id}.csv"'
        },
    )
