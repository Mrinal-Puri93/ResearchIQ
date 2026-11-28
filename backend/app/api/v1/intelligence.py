from typing import Literal

from fastapi import APIRouter, Query

from app.api.deps import DbSession, WorkspaceUser
from app.schemas.intelligence import (
    ClaimExtractRequest,
    ClaimsExplorerResponse,
    ContradictionAnalysisResponse,
    ContradictionAnalyzeRequest,
    ReproducibilityAnalyzeRequest,
    ReproducibilityReportResponse,
    ResearchTimelineResponse,
)
from app.services.intelligence_service import ResearchIntelligenceService

router = APIRouter(prefix="/intelligence", tags=["Advanced Research Intelligence"])


@router.post(
    "/claims/extract",
    response_model=ClaimsExplorerResponse,
    summary="Extract research claims and verify supporting passages across 1-10 processed papers",
)
def extract_claims(
    payload: ClaimExtractRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> ClaimsExplorerResponse:
    service = ResearchIntelligenceService(db=db)
    return service.extract_claims(user_id=user.id, payload=payload)


@router.get(
    "/claims",
    response_model=ClaimsExplorerResponse,
    summary="List extracted claims with support classification and linked evidence passages",
)
def list_claims(
    db: DbSession,
    user: WorkspaceUser,
    paper_id: int | None = Query(default=None),
    support_status: Literal["supported", "uncertain", "unsupported"] | None = Query(default=None),
) -> ClaimsExplorerResponse:
    service = ResearchIntelligenceService(db=db)
    return service.list_claims(
        user_id=user.id,
        paper_id=paper_id,
        support_status=support_status,
    )


@router.post(
    "/contradictions/analyze",
    response_model=ContradictionAnalysisResponse,
    summary="Detect cross-paper contradictions while accounting for experimental conditions",
)
def analyze_contradictions(
    payload: ContradictionAnalyzeRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> ContradictionAnalysisResponse:
    service = ResearchIntelligenceService(db=db)
    return service.analyze_contradictions(user_id=user.id, payload=payload)


@router.get(
    "/contradictions",
    response_model=list[ContradictionAnalysisResponse],
    summary="List persisted contradiction detection analyses",
)
def list_contradiction_analyses(
    db: DbSession,
    user: WorkspaceUser,
) -> list[ContradictionAnalysisResponse]:
    service = ResearchIntelligenceService(db=db)
    return service.list_contradiction_analyses(user_id=user.id)


@router.get(
    "/timeline",
    response_model=ResearchTimelineResponse,
    summary="Build publication-year research timeline with landmark papers and graph-linked topics",
)
def get_research_timeline(
    db: DbSession,
    user: WorkspaceUser,
    topic: str | None = Query(default=None),
    year_from: int | None = Query(default=None),
    year_to: int | None = Query(default=None),
) -> ResearchTimelineResponse:
    service = ResearchIntelligenceService(db=db)
    return service.get_research_timeline(
        user_id=user.id,
        topic=topic,
        year_from=year_from,
        year_to=year_to,
    )


@router.post(
    "/reproducibility/analyze",
    response_model=list[ReproducibilityReportResponse],
    summary="Audit datasets, model configs, hyperparameters, code/dataset links, and missing settings",
)
def analyze_reproducibility(
    payload: ReproducibilityAnalyzeRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> list[ReproducibilityReportResponse]:
    service = ResearchIntelligenceService(db=db)
    return service.analyze_reproducibility(user_id=user.id, payload=payload)


@router.get(
    "/reproducibility",
    response_model=list[ReproducibilityReportResponse],
    summary="List stored reproducibility reports filtered optionally by paper_id",
)
def list_reproducibility_reports(
    db: DbSession,
    user: WorkspaceUser,
    paper_id: int | None = Query(default=None),
) -> list[ReproducibilityReportResponse]:
    service = ResearchIntelligenceService(db=db)
    return service.list_reproducibility_reports(user_id=user.id, paper_id=paper_id)
