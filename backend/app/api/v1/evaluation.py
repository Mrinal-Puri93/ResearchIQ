from fastapi import APIRouter, status

from app.api.deps import DbSession, WorkspaceUser
from app.evaluation.service import EvaluationService
from app.schemas.evaluation import (
    BenchmarkCaseInput,
    EvaluationHistoryItem,
    EvaluationRunRequest,
    EvaluationRunResponse,
)

router = APIRouter(prefix="/evaluation", tags=["RAG Evaluation & Benchmarks"])


@router.get(
    "/default-dataset",
    response_model=list[BenchmarkCaseInput],
    summary="Generate an evaluation dataset from processed workspace papers",
)
def get_default_benchmark_dataset(
    db: DbSession,
    user: WorkspaceUser,
) -> list[BenchmarkCaseInput]:
    return EvaluationService(db=db).get_default_dataset(user_id=user.id)


@router.post(
    "/run",
    response_model=EvaluationRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run retrieval, citation, and RAGAS benchmarks across RAG architectures",
)
def run_evaluation(
    payload: EvaluationRunRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> EvaluationRunResponse:
    return EvaluationService(db=db).run_benchmark(payload=payload, user_id=user.id)


@router.get(
    "/runs",
    response_model=list[EvaluationHistoryItem],
    summary="List persisted RAG evaluation and architecture comparison runs",
)
def list_evaluation_runs(
    db: DbSession,
    user: WorkspaceUser,
) -> list[EvaluationHistoryItem]:
    return EvaluationService(db=db).list_runs(user_id=user.id)


@router.get(
    "/runs/{run_id}",
    response_model=EvaluationRunResponse,
    summary="Inspect detailed metrics and per-query traces for an evaluation run",
)
def get_evaluation_run(
    run_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> EvaluationRunResponse:
    return EvaluationService(db=db).get_run(run_id=run_id, user_id=user.id)


@router.delete(
    "/runs/{run_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a saved evaluation run",
)
def delete_evaluation_run(
    run_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> None:
    EvaluationService(db=db).delete_run(run_id=run_id, user_id=user.id)
