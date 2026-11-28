from fastapi import APIRouter, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import selectinload

from app.api.deps import DbSession, WorkspaceUser
from app.core.exceptions import NotFoundError
from app.models.paper import Paper
from app.models.workspace import (
    PaperReadingProgress,
    WorkspaceBookmark,
    WorkspaceCollection,
    WorkspaceCollectionPaper,
    WorkspaceNote,
)
from app.schemas.workspace import (
    BookmarkCreateRequest,
    BookmarkType,
    CollectionCreateRequest,
    CollectionPaperRequest,
    NoteCreateRequest,
    NoteUpdateRequest,
    ReadingProgressResponse,
    ReadingProgressUpdateRequest,
    WorkspaceBookmarkResponse,
    WorkspaceCollectionResponse,
    WorkspaceNoteResponse,
    WorkspaceOverviewResponse,
    WorkspacePaperRef,
)

router = APIRouter(prefix="/workspace", tags=["Personal Research Workspace"])


def _verify_owned_paper(db: DbSession, user_id: int, paper_id: int) -> Paper:
    paper = db.scalar(select(Paper).where(Paper.id == paper_id, Paper.user_id == user_id))
    if paper is None:
        raise NotFoundError(f"Paper {paper_id} not found")
    return paper


def _serialize_collection(
    db: DbSession,
    collection: WorkspaceCollection,
    user_id: int,
) -> WorkspaceCollectionResponse:
    paper_ids = [item.paper_id for item in collection.items]
    papers_map: dict[int, Paper] = {}
    if paper_ids:
        rows = db.scalars(
            select(Paper).where(Paper.user_id == user_id, Paper.id.in_(paper_ids))
        ).all()
        papers_map = {p.id: p for p in rows}
    paper_refs = [
        WorkspacePaperRef(
            paper_id=p.id,
            title=p.title,
            authors=p.authors,
            publication_year=p.publication_year,
            page_count=p.page_count,
        )
        for pid in paper_ids
        if (p := papers_map.get(pid)) is not None
    ]
    return WorkspaceCollectionResponse(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        color=collection.color,
        paper_ids=[ref.paper_id for ref in paper_refs],
        papers=paper_refs,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


def _list_collections(db: DbSession, user_id: int) -> list[WorkspaceCollectionResponse]:
    rows = db.scalars(
        select(WorkspaceCollection)
        .options(selectinload(WorkspaceCollection.items))
        .where(WorkspaceCollection.user_id == user_id)
        .order_by(desc(WorkspaceCollection.updated_at))
    ).all()
    return [_serialize_collection(db, c, user_id) for c in rows]


def _list_bookmarks(
    db: DbSession,
    user_id: int,
    paper_id: int | None = None,
    bookmark_type: BookmarkType | None = None,
) -> list[WorkspaceBookmarkResponse]:
    stmt = (
        select(WorkspaceBookmark, Paper)
        .join(Paper, WorkspaceBookmark.paper_id == Paper.id)
        .where(WorkspaceBookmark.user_id == user_id)
    )
    if paper_id is not None:
        stmt = stmt.where(WorkspaceBookmark.paper_id == paper_id)
    if bookmark_type is not None:
        stmt = stmt.where(WorkspaceBookmark.bookmark_type == bookmark_type)
    rows = db.execute(stmt.order_by(desc(WorkspaceBookmark.created_at))).all()
    return [
        WorkspaceBookmarkResponse(
            id=bm.id,
            paper_id=bm.paper_id,
            paper_title=p.title,
            authors=p.authors,
            publication_year=p.publication_year,
            bookmark_type=bm.bookmark_type,  # type: ignore[arg-type]
            chunk_id=bm.chunk_id,
            page_number=bm.page_number,
            section_name=bm.section_name,
            passage_text=bm.passage_text,
            label=bm.label,
            created_at=bm.created_at,
        )
        for bm, p in rows
    ]


def _list_notes(
    db: DbSession,
    user_id: int,
    paper_id: int | None = None,
) -> list[WorkspaceNoteResponse]:
    stmt = (
        select(WorkspaceNote, Paper)
        .outerjoin(Paper, WorkspaceNote.paper_id == Paper.id)
        .where(WorkspaceNote.user_id == user_id)
    )
    if paper_id is not None:
        stmt = stmt.where(WorkspaceNote.paper_id == paper_id)
    rows = db.execute(stmt.order_by(desc(WorkspaceNote.updated_at))).all()
    return [
        WorkspaceNoteResponse(
            id=n.id,
            paper_id=n.paper_id,
            paper_title=p.title if p is not None else None,
            page_number=n.page_number,
            title=n.title,
            content=n.content,
            created_at=n.created_at,
            updated_at=n.updated_at,
        )
        for n, p in rows
    ]


def _list_reading_progress(db: DbSession, user_id: int) -> list[ReadingProgressResponse]:
    rows = db.execute(
        select(PaperReadingProgress, Paper)
        .join(Paper, PaperReadingProgress.paper_id == Paper.id)
        .where(PaperReadingProgress.user_id == user_id)
        .order_by(desc(PaperReadingProgress.updated_at))
    ).all()
    return [
        ReadingProgressResponse(
            id=prog.id,
            paper_id=prog.paper_id,
            paper_title=p.title,
            authors=p.authors,
            publication_year=p.publication_year,
            status=prog.status,  # type: ignore[arg-type]
            current_page=prog.current_page,
            total_pages=prog.total_pages or p.page_count,
            progress_percent=prog.progress_percent,
            updated_at=prog.updated_at,
        )
        for prog, p in rows
    ]


@router.get("/overview", response_model=WorkspaceOverviewResponse)
def get_workspace_overview(db: DbSession, user: WorkspaceUser) -> WorkspaceOverviewResponse:
    return WorkspaceOverviewResponse(
        collections=_list_collections(db, user.id),
        bookmarks=_list_bookmarks(db, user.id),
        notes=_list_notes(db, user.id),
        reading_progress=_list_reading_progress(db, user.id),
    )


# --- Collections ---


@router.get("/collections", response_model=list[WorkspaceCollectionResponse])
def list_collections(db: DbSession, user: WorkspaceUser) -> list[WorkspaceCollectionResponse]:
    return _list_collections(db, user.id)


@router.post(
    "/collections",
    response_model=WorkspaceCollectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_collection(
    payload: CollectionCreateRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> WorkspaceCollectionResponse:
    row = WorkspaceCollection(
        user_id=user.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        color=payload.color,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    loaded = db.scalar(
        select(WorkspaceCollection)
        .options(selectinload(WorkspaceCollection.items))
        .where(WorkspaceCollection.id == row.id)
    )
    assert loaded is not None
    return _serialize_collection(db, loaded, user.id)


@router.delete("/collections/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(collection_id: int, db: DbSession, user: WorkspaceUser) -> None:
    row = db.scalar(
        select(WorkspaceCollection).where(
            WorkspaceCollection.id == collection_id,
            WorkspaceCollection.user_id == user.id,
        )
    )
    if row is None:
        raise NotFoundError(f"Collection {collection_id} not found")
    db.delete(row)
    db.commit()


@router.post(
    "/collections/{collection_id}/papers",
    response_model=WorkspaceCollectionResponse,
)
def add_paper_to_collection(
    collection_id: int,
    payload: CollectionPaperRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> WorkspaceCollectionResponse:
    collection = db.scalar(
        select(WorkspaceCollection)
        .options(selectinload(WorkspaceCollection.items))
        .where(
            WorkspaceCollection.id == collection_id,
            WorkspaceCollection.user_id == user.id,
        )
    )
    if collection is None:
        raise NotFoundError(f"Collection {collection_id} not found")
    _verify_owned_paper(db, user.id, payload.paper_id)

    exists = any(item.paper_id == payload.paper_id for item in collection.items)
    if not exists:
        db.add(
            WorkspaceCollectionPaper(
                collection_id=collection.id,
                paper_id=payload.paper_id,
            )
        )
        db.commit()
        db.refresh(collection)
        collection = db.scalar(
            select(WorkspaceCollection)
            .options(selectinload(WorkspaceCollection.items))
            .where(WorkspaceCollection.id == collection.id)
        )
        assert collection is not None
    return _serialize_collection(db, collection, user.id)


@router.delete(
    "/collections/{collection_id}/papers/{paper_id}",
    response_model=WorkspaceCollectionResponse,
)
def remove_paper_from_collection(
    collection_id: int,
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> WorkspaceCollectionResponse:
    collection = db.scalar(
        select(WorkspaceCollection)
        .options(selectinload(WorkspaceCollection.items))
        .where(
            WorkspaceCollection.id == collection_id,
            WorkspaceCollection.user_id == user.id,
        )
    )
    if collection is None:
        raise NotFoundError(f"Collection {collection_id} not found")
    link = db.scalar(
        select(WorkspaceCollectionPaper).where(
            WorkspaceCollectionPaper.collection_id == collection_id,
            WorkspaceCollectionPaper.paper_id == paper_id,
        )
    )
    if link is not None:
        db.delete(link)
        db.commit()
    loaded = db.scalar(
        select(WorkspaceCollection)
        .options(selectinload(WorkspaceCollection.items))
        .where(WorkspaceCollection.id == collection_id)
    )
    assert loaded is not None
    return _serialize_collection(db, loaded, user.id)


# --- Bookmarks ---


@router.get("/bookmarks", response_model=list[WorkspaceBookmarkResponse])
def list_bookmarks(
    db: DbSession,
    user: WorkspaceUser,
    paper_id: int | None = Query(default=None),
    bookmark_type: BookmarkType | None = Query(default=None),
) -> list[WorkspaceBookmarkResponse]:
    return _list_bookmarks(db, user.id, paper_id=paper_id, bookmark_type=bookmark_type)


@router.post(
    "/bookmarks",
    response_model=WorkspaceBookmarkResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_bookmark(
    payload: BookmarkCreateRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> WorkspaceBookmarkResponse:
    paper = _verify_owned_paper(db, user.id, payload.paper_id)

    # Deduplicate whole-paper bookmarks or identical chunk bookmarks cleanly
    dup_stmt = select(WorkspaceBookmark).where(
        WorkspaceBookmark.user_id == user.id,
        WorkspaceBookmark.paper_id == paper.id,
        WorkspaceBookmark.bookmark_type == payload.bookmark_type,
    )
    if payload.bookmark_type == "passage":
        if payload.chunk_id:
            dup_stmt = dup_stmt.where(WorkspaceBookmark.chunk_id == payload.chunk_id)
        else:
            dup_stmt = dup_stmt.where(
                WorkspaceBookmark.page_number == payload.page_number,
                WorkspaceBookmark.passage_text == payload.passage_text,
            )
    existing = db.scalar(dup_stmt)
    if existing is not None:
        return WorkspaceBookmarkResponse(
            id=existing.id,
            paper_id=existing.paper_id,
            paper_title=paper.title,
            authors=paper.authors,
            publication_year=paper.publication_year,
            bookmark_type=existing.bookmark_type,  # type: ignore[arg-type]
            chunk_id=existing.chunk_id,
            page_number=existing.page_number,
            section_name=existing.section_name,
            passage_text=existing.passage_text,
            label=existing.label,
            created_at=existing.created_at,
        )

    row = WorkspaceBookmark(
        user_id=user.id,
        paper_id=paper.id,
        bookmark_type=payload.bookmark_type,
        chunk_id=payload.chunk_id,
        page_number=payload.page_number,
        section_name=payload.section_name,
        passage_text=payload.passage_text.strip() if payload.passage_text else None,
        label=payload.label.strip() if payload.label else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return WorkspaceBookmarkResponse(
        id=row.id,
        paper_id=row.paper_id,
        paper_title=paper.title,
        authors=paper.authors,
        publication_year=paper.publication_year,
        bookmark_type=row.bookmark_type,  # type: ignore[arg-type]
        chunk_id=row.chunk_id,
        page_number=row.page_number,
        section_name=row.section_name,
        passage_text=row.passage_text,
        label=row.label,
        created_at=row.created_at,
    )


@router.delete("/bookmarks/{bookmark_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark(bookmark_id: int, db: DbSession, user: WorkspaceUser) -> None:
    row = db.scalar(
        select(WorkspaceBookmark).where(
            WorkspaceBookmark.id == bookmark_id,
            WorkspaceBookmark.user_id == user.id,
        )
    )
    if row is None:
        raise NotFoundError(f"Bookmark {bookmark_id} not found")
    db.delete(row)
    db.commit()


# --- Personal Notes ---


@router.get("/notes", response_model=list[WorkspaceNoteResponse])
def list_notes(
    db: DbSession,
    user: WorkspaceUser,
    paper_id: int | None = Query(default=None),
) -> list[WorkspaceNoteResponse]:
    return _list_notes(db, user.id, paper_id=paper_id)


@router.post(
    "/notes",
    response_model=WorkspaceNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_note(
    payload: NoteCreateRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> WorkspaceNoteResponse:
    paper: Paper | None = None
    if payload.paper_id is not None:
        paper = _verify_owned_paper(db, user.id, payload.paper_id)

    row = WorkspaceNote(
        user_id=user.id,
        paper_id=paper.id if paper is not None else None,
        page_number=payload.page_number,
        title=payload.title.strip(),
        content=payload.content.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return WorkspaceNoteResponse(
        id=row.id,
        paper_id=row.paper_id,
        paper_title=paper.title if paper is not None else None,
        page_number=row.page_number,
        title=row.title,
        content=row.content,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.patch("/notes/{note_id}", response_model=WorkspaceNoteResponse)
def update_note(
    note_id: int,
    payload: NoteUpdateRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> WorkspaceNoteResponse:
    row = db.scalar(
        select(WorkspaceNote).where(
            WorkspaceNote.id == note_id,
            WorkspaceNote.user_id == user.id,
        )
    )
    if row is None:
        raise NotFoundError(f"Note {note_id} not found")
    if payload.title is not None:
        row.title = payload.title.strip()
    if payload.content is not None:
        row.content = payload.content.strip()
    if payload.page_number is not None:
        row.page_number = payload.page_number
    db.commit()
    db.refresh(row)

    paper_title = None
    if row.paper_id is not None:
        paper = db.scalar(select(Paper).where(Paper.id == row.paper_id))
        paper_title = paper.title if paper is not None else None

    return WorkspaceNoteResponse(
        id=row.id,
        paper_id=row.paper_id,
        paper_title=paper_title,
        page_number=row.page_number,
        title=row.title,
        content=row.content,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, db: DbSession, user: WorkspaceUser) -> None:
    row = db.scalar(
        select(WorkspaceNote).where(
            WorkspaceNote.id == note_id,
            WorkspaceNote.user_id == user.id,
        )
    )
    if row is None:
        raise NotFoundError(f"Note {note_id} not found")
    db.delete(row)
    db.commit()


# --- Reading Progress ---


@router.get("/reading-progress", response_model=list[ReadingProgressResponse])
def list_reading_progress(db: DbSession, user: WorkspaceUser) -> list[ReadingProgressResponse]:
    return _list_reading_progress(db, user.id)


@router.put("/reading-progress/{paper_id}", response_model=ReadingProgressResponse)
def upsert_reading_progress(
    paper_id: int,
    payload: ReadingProgressUpdateRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> ReadingProgressResponse:
    paper = _verify_owned_paper(db, user.id, paper_id)
    total_pages = payload.total_pages or paper.page_count or max(1, payload.current_page)
    clamped_page = max(1, min(total_pages, payload.current_page))

    if payload.status == "completed":
        pct = 100
        clamped_page = total_pages
    elif payload.progress_percent is not None:
        pct = payload.progress_percent
    elif payload.status == "to_read" and clamped_page <= 1:
        pct = 0
    else:
        pct = min(100, max(0, round((clamped_page / max(1, total_pages)) * 100)))

    row = db.scalar(
        select(PaperReadingProgress).where(
            PaperReadingProgress.user_id == user.id,
            PaperReadingProgress.paper_id == paper.id,
        )
    )
    if row is None:
        row = PaperReadingProgress(
            user_id=user.id,
            paper_id=paper.id,
            status=payload.status,
            current_page=clamped_page,
            total_pages=total_pages,
            progress_percent=pct,
        )
        db.add(row)
    else:
        row.status = payload.status
        row.current_page = clamped_page
        row.total_pages = total_pages
        row.progress_percent = pct

    db.commit()
    db.refresh(row)
    return ReadingProgressResponse(
        id=row.id,
        paper_id=row.paper_id,
        paper_title=paper.title,
        authors=paper.authors,
        publication_year=paper.publication_year,
        status=row.status,  # type: ignore[arg-type]
        current_page=row.current_page,
        total_pages=row.total_pages,
        progress_percent=row.progress_percent,
        updated_at=row.updated_at,
    )
