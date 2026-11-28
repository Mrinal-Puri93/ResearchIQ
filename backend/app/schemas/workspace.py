from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CollectionColor = Literal["violet", "emerald", "blue", "amber"]
BookmarkType = Literal["paper", "passage"]
ReadingStatus = Literal["to_read", "reading", "completed"]


class WorkspacePaperRef(BaseModel):
    paper_id: int
    title: str
    authors: str | None = None
    publication_year: int | None = None
    page_count: int | None = None


class CollectionCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    color: CollectionColor = "violet"


class CollectionPaperRequest(BaseModel):
    paper_id: int


class WorkspaceCollectionResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    color: str
    paper_ids: list[int] = Field(default_factory=list)
    papers: list[WorkspacePaperRef] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class BookmarkCreateRequest(BaseModel):
    paper_id: int
    bookmark_type: BookmarkType = "paper"
    chunk_id: str | None = Field(default=None, max_length=128)
    page_number: int | None = Field(default=None, ge=1)
    section_name: str | None = Field(default=None, max_length=120)
    passage_text: str | None = Field(default=None, max_length=4000)
    label: str | None = Field(default=None, max_length=200)


class WorkspaceBookmarkResponse(BaseModel):
    id: int
    paper_id: int
    paper_title: str
    authors: str | None = None
    publication_year: int | None = None
    bookmark_type: BookmarkType
    chunk_id: str | None = None
    page_number: int | None = None
    section_name: str | None = None
    passage_text: str | None = None
    label: str | None = None
    created_at: datetime


class NoteCreateRequest(BaseModel):
    paper_id: int | None = None
    page_number: int | None = Field(default=None, ge=1)
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=10000)


class NoteUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, min_length=1, max_length=10000)
    page_number: int | None = Field(default=None, ge=1)


class WorkspaceNoteResponse(BaseModel):
    id: int
    paper_id: int | None = None
    paper_title: str | None = None
    page_number: int | None = None
    title: str
    content: str
    created_at: datetime
    updated_at: datetime


class ReadingProgressUpdateRequest(BaseModel):
    status: ReadingStatus = "reading"
    current_page: int = Field(default=1, ge=1)
    total_pages: int | None = Field(default=None, ge=1)
    progress_percent: int | None = Field(default=None, ge=0, le=100)


class ReadingProgressResponse(BaseModel):
    id: int
    paper_id: int
    paper_title: str
    authors: str | None = None
    publication_year: int | None = None
    status: ReadingStatus
    current_page: int
    total_pages: int | None = None
    progress_percent: int
    updated_at: datetime


class WorkspaceOverviewResponse(BaseModel):
    collections: list[WorkspaceCollectionResponse]
    bookmarks: list[WorkspaceBookmarkResponse]
    notes: list[WorkspaceNoteResponse]
    reading_progress: list[ReadingProgressResponse]
