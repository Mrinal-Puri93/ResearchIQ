from enum import StrEnum

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class PaperStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class EmbeddingStatus(StrEnum):
    PENDING = "pending"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"


class Paper(TimestampMixin, Base):
    """Uploaded academic research paper and extracted metadata."""

    __tablename__ = "papers"
    __table_args__ = (
        Index("ix_papers_user_created", "user_id", "created_at"),
        Index("ix_papers_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    authors: Mapped[str | None] = mapped_column(Text, nullable=True)
    abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    venue: Mapped[str | None] = mapped_column(String(255), nullable=True)
    doi: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    keywords: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    references: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    metadata_fingerprint: Mapped[str | None] = mapped_column(
        String(64), index=True, nullable=True
    )
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_engine: Mapped[str | None] = mapped_column(String(32), nullable=True)

    status: Mapped[str] = mapped_column(
        String(32),
        default=PaperStatus.UPLOADED.value,
        index=True,
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    embedding_status: Mapped[str] = mapped_column(
        String(32),
        default=EmbeddingStatus.PENDING.value,
        index=True,
        nullable=False,
    )
    embedding_model: Mapped[str | None] = mapped_column(String(150), nullable=True)
    indexed_chunks_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    graph_status: Mapped[str] = mapped_column(
        String(32),
        default="pending",
        index=True,
        nullable=False,
    )
    graph_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    owner: Mapped["User"] = relationship(back_populates="papers")  # type: ignore[name-defined]  # noqa: F821
    sections: Mapped[list["PaperSection"]] = relationship(
        back_populates="paper",
        cascade="all, delete-orphan",
        order_by="PaperSection.section_order",
    )
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="paper",
        cascade="all, delete-orphan",
        order_by="DocumentChunk.chunk_index",
    )
    processing_events: Mapped[list["PaperProcessingStatus"]] = relationship(
        back_populates="paper",
        cascade="all, delete-orphan",
        order_by="PaperProcessingStatus.id",
    )


class PaperSection(TimestampMixin, Base):
    """Logical academic section identified within an ingested research paper."""

    __tablename__ = "paper_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    section_name: Mapped[str] = mapped_column(String(120), nullable=False)
    section_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_preview: Mapped[str | None] = mapped_column(Text, nullable=True)

    paper: Mapped["Paper"] = relationship(back_populates="sections")


class DocumentChunk(TimestampMixin, Base):
    """Section-aware document chunk preserving paper, page, and section provenance."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_paper_chunk_idx", "paper_id", "chunk_index"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    chunk_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    section_name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    qdrant_point_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(150), nullable=True)
    is_indexed: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    metadata_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)

    paper: Mapped["Paper"] = relationship(back_populates="chunks")


class PaperProcessingStatus(TimestampMixin, Base):
    """Stage-level processing log for ingestion observability and progress display."""

    __tablename__ = "paper_processing_status"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)

    paper: Mapped["Paper"] = relationship(back_populates="processing_events")
