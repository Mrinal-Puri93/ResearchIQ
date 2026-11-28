from fastapi import APIRouter, Query, status

from app.api.deps import DbSession, WorkspaceUser
from app.embeddings.service import EmbeddingIndexingService
from app.schemas.embeddings import (
    EmbeddingIndexResponse,
    EmbeddingStatusOverviewResponse,
    SemanticSearchHitResponse,
    SemanticSearchRequest,
    SemanticSearchResponse,
)

router = APIRouter(prefix="/embeddings", tags=["Embeddings & Vector Search"])


@router.get(
    "/status",
    response_model=EmbeddingStatusOverviewResponse,
    summary="Inspect embedding progress and Qdrant collection status",
)
def get_embedding_status(
    db: DbSession,
    user: WorkspaceUser,
) -> EmbeddingStatusOverviewResponse:
    service = EmbeddingIndexingService(db=db)
    return service.get_overview(user_id=user.id)


@router.post(
    "/papers/{paper_id}/index",
    response_model=EmbeddingIndexResponse,
    summary="Generate and upsert BGE embeddings for a paper's chunks into Qdrant",
)
def index_paper_embeddings(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
    force: bool = Query(default=False),
) -> EmbeddingIndexResponse:
    service = EmbeddingIndexingService(db=db)
    return service.index_paper(paper_id=paper_id, user_id=user.id, force_reprocess=force)


@router.delete(
    "/papers/{paper_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete all Qdrant vectors for a paper",
)
def delete_paper_vectors(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> None:
    service = EmbeddingIndexingService(db=db)
    service.delete_paper_vectors(paper_id=paper_id, user_id=user.id)


@router.post(
    "/search",
    response_model=SemanticSearchResponse,
    summary="Execute vector similarity search across indexed research paper chunks",
)
def semantic_search(
    payload: SemanticSearchRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> SemanticSearchResponse:
    service = EmbeddingIndexingService(db=db)
    hits = service.semantic_search(
        query=payload.query,
        user_id=user.id,
        paper_ids=payload.paper_ids,
        section_name=payload.section_name,
        limit=payload.limit,
    )
    return SemanticSearchResponse(
        query=payload.query,
        embedding_model=service.embedder.model_name,
        total_hits=len(hits),
        hits=[
            SemanticSearchHitResponse(
                score=hit.score,
                paper_id=hit.paper_id,
                chunk_id=hit.chunk_id,
                page_number=hit.page_number,
                section_name=hit.section_name,
                paper_title=hit.paper_title,
                content=hit.content,
            )
            for hit in hits
        ],
    )
