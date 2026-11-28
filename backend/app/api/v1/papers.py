from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import load_only, selectinload

from app.api.deps import DbSession, WorkspaceUser
from app.core.config import get_settings
from app.core.exceptions import NotFoundError, PayloadTooLargeError
from app.core.logging import get_logger
from app.embeddings.service import EmbeddingIndexingService
from app.ingestion.service import PaperIngestionService
from app.ingestion.validator import sanitize_filename
from app.knowledge_graph.service import KnowledgeGraphService
from app.models.paper import DocumentChunk, Paper, PaperSection
from app.schemas.embeddings import EmbeddingIndexResponse
from app.schemas.paper import (
    DocumentChunkResponse,
    PaperChunkPageResponse,
    PaperDetailResponse,
    PaperListItemResponse,
)

router = APIRouter(prefix="/papers", tags=["Papers"])
logger = get_logger(__name__)


def _get_owned_paper(db: DbSession, user_id: int, paper_id: int) -> Paper:
    paper = db.scalar(
        select(Paper)
        .options(
            selectinload(Paper.sections),
            selectinload(Paper.chunks),
            selectinload(Paper.processing_events),
        )
        .where(Paper.id == paper_id, Paper.user_id == user_id)
    )
    if paper is None:
        raise NotFoundError(f"Paper {paper_id} not found")
    return paper


async def _read_upload_with_limit(file: UploadFile, max_size_mb: int) -> bytes:
    """Read an uploaded file stream in chunks and reject payloads above MAX_UPLOAD_SIZE_MB."""
    max_bytes = max_size_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise PayloadTooLargeError(
                f"PDF size exceeds the {max_size_mb} MB upload limit."
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/upload",
    response_model=PaperDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload, ingest, and index an academic PDF research paper",
)
async def upload_paper(
    db: DbSession,
    user: WorkspaceUser,
    file: Annotated[UploadFile, File(...)],
    use_docling: Annotated[bool, Form()] = False,
    auto_index: Annotated[bool, Form()] = True,
) -> PaperDetailResponse:
    settings = get_settings()
    content = await _read_upload_with_limit(file, max_size_mb=settings.MAX_UPLOAD_SIZE_MB)
    service = PaperIngestionService(db=db)
    paper = service.ingest_pdf(
        user_id=user.id,
        file_name=file.filename,
        content=content,
        prefer_docling=use_docling,
    )

    if auto_index:
        try:
            EmbeddingIndexingService(db=db).index_paper(
                paper_id=paper.id,
                user_id=user.id,
                force_reprocess=False,
            )
        except Exception as exc:
            logger.warning(
                "auto_index_skipped_or_failed",
                paper_id=paper.id,
                error=str(exc),
            )

    loaded = _get_owned_paper(db, user.id, paper.id)
    return PaperDetailResponse.model_validate(loaded)


@router.post(
    "/{paper_id}/reprocess",
    response_model=EmbeddingIndexResponse,
    summary="Re-index or force-reprocess vector embeddings for an ingested paper",
)
def reprocess_paper_embeddings(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
    force: bool = Query(default=True),
) -> EmbeddingIndexResponse:
    service = EmbeddingIndexingService(db=db)
    return service.index_paper(paper_id=paper_id, user_id=user.id, force_reprocess=force)


@router.get(
    "",
    response_model=list[PaperListItemResponse],
    summary="List uploaded research papers for the active workspace user",
)
def list_papers(
    db: DbSession,
    user: WorkspaceUser,
    search: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[PaperListItemResponse]:
    stmt = (
        select(Paper)
        .options(
            load_only(
                Paper.id,
                Paper.title,
                Paper.authors,
                Paper.publication_year,
                Paper.doi,
                Paper.keywords,
                Paper.file_name,
                Paper.file_size_bytes,
                Paper.page_count,
                Paper.extraction_engine,
                Paper.status,
                Paper.embedding_status,
                Paper.embedding_model,
                Paper.indexed_chunks_count,
                Paper.embedding_error,
                Paper.created_at,
            )
        )
        .where(Paper.user_id == user.id)
    )

    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Paper.title.ilike(term),
                Paper.authors.ilike(term),
                Paper.abstract.ilike(term),
                Paper.doi.ilike(term),
            )
        )

    if status_filter and status_filter.strip() and status_filter != "all":
        stmt = stmt.where(Paper.status == status_filter.strip())

    papers = db.scalars(stmt.order_by(desc(Paper.created_at)).offset(offset).limit(limit)).all()
    if not papers:
        return []

    paper_ids = [p.id for p in papers]
    chunk_counts = dict(
        db.execute(
            select(DocumentChunk.paper_id, func.count(DocumentChunk.id))
            .where(DocumentChunk.paper_id.in_(paper_ids))
            .group_by(DocumentChunk.paper_id)
        ).all()
    )
    section_counts = dict(
        db.execute(
            select(PaperSection.paper_id, func.count(PaperSection.id))
            .where(PaperSection.paper_id.in_(paper_ids))
            .group_by(PaperSection.paper_id)
        ).all()
    )

    return [
        PaperListItemResponse(
            id=paper.id,
            title=paper.title,
            authors=paper.authors,
            publication_year=paper.publication_year,
            doi=paper.doi,
            keywords=paper.keywords,
            file_name=paper.file_name,
            file_size_bytes=paper.file_size_bytes,
            page_count=paper.page_count,
            extraction_engine=paper.extraction_engine,
            status=paper.status,
            embedding_status=paper.embedding_status,
            embedding_model=paper.embedding_model,
            indexed_chunks_count=paper.indexed_chunks_count,
            embedding_error=paper.embedding_error,
            chunk_count=chunk_counts.get(paper.id, 0),
            section_count=section_counts.get(paper.id, 0),
            created_at=paper.created_at,
        )
        for paper in papers
    ]


@router.get(
    "/{paper_id}",
    response_model=PaperDetailResponse,
    summary="Fetch full paper metadata, sections, chunks, and processing events",
)
def get_paper_detail(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> PaperDetailResponse:
    paper = _get_owned_paper(db, user.id, paper_id)
    return PaperDetailResponse.model_validate(paper)


@router.get(
    "/{paper_id}/chunks",
    response_model=PaperChunkPageResponse,
    summary="List or filter section-aware chunks for a paper",
)
def get_paper_chunks(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
    section_name: str | None = Query(default=None),
    page_number: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> PaperChunkPageResponse:
    paper = db.scalar(select(Paper).where(Paper.id == paper_id, Paper.user_id == user.id))
    if paper is None:
        raise NotFoundError(f"Paper {paper_id} not found")

    stmt = select(DocumentChunk).where(DocumentChunk.paper_id == paper_id)
    count_stmt = select(func.count(DocumentChunk.id)).where(DocumentChunk.paper_id == paper_id)

    if section_name:
        stmt = stmt.where(DocumentChunk.section_name == section_name)
        count_stmt = count_stmt.where(DocumentChunk.section_name == section_name)
    if page_number is not None:
        stmt = stmt.where(DocumentChunk.page_number == page_number)
        count_stmt = count_stmt.where(DocumentChunk.page_number == page_number)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(DocumentChunk.chunk_index).offset(offset).limit(limit)
    ).all()

    return PaperChunkPageResponse(
        paper_id=paper_id,
        total_chunks=total,
        items=[DocumentChunkResponse.model_validate(row) for row in rows],
    )


@router.get(
    "/{paper_id}/pdf",
    summary="Stream stored PDF inline for browser preview",
)
def preview_paper_pdf(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> FileResponse:
    paper = db.scalar(select(Paper).where(Paper.id == paper_id, Paper.user_id == user.id))
    if paper is None:
        raise NotFoundError(f"Paper {paper_id} not found")

    upload_root = Path(get_settings().UPLOAD_DIR).resolve()
    pdf_path = Path(paper.file_path).resolve()
    if not pdf_path.is_relative_to(upload_root) or not pdf_path.is_file():
        raise NotFoundError("Stored PDF file is missing on disk")

    safe_download_name = sanitize_filename(paper.file_name)
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{safe_download_name}"'},
    )


@router.delete(
    "/{paper_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a research paper, its Qdrant vectors, and its stored PDF",
)
def delete_paper(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> None:
    paper = db.scalar(select(Paper).where(Paper.id == paper_id, Paper.user_id == user.id))
    if paper is None:
        raise NotFoundError(f"Paper {paper_id} not found")

    try:
        EmbeddingIndexingService(db=db).vector_store.delete_paper_vectors(paper.id)
    except Exception as exc:
        logger.warning(
            "qdrant_cleanup_failed_during_paper_delete",
            paper_id=paper.id,
            error=str(exc),
        )

    try:
        KnowledgeGraphService(db=db).delete_paper(paper.id)
    except Exception as exc:
        logger.warning(
            "graph_cleanup_failed_during_paper_delete",
            paper_id=paper.id,
            error=str(exc),
        )

    pdf_path = Path(paper.file_path)
    db.delete(paper)
    db.commit()
    pdf_path.unlink(missing_ok=True)
