from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class WorkspaceCollection(TimestampMixin, Base):
    """User-organized thematic collection of research papers."""

    __tablename__ = "workspace_collections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color: Mapped[str] = mapped_column(String(32), default="violet", nullable=False)

    items: Mapped[list["WorkspaceCollectionPaper"]] = relationship(
        back_populates="collection",
        cascade="all, delete-orphan",
        order_by="WorkspaceCollectionPaper.id",
    )


class WorkspaceCollectionPaper(TimestampMixin, Base):
    """Association linking a Paper to a WorkspaceCollection."""

    __tablename__ = "workspace_collection_papers"
    __table_args__ = (
        UniqueConstraint("collection_id", "paper_id", name="uq_collection_paper"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    collection_id: Mapped[int] = mapped_column(
        ForeignKey("workspace_collections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    collection: Mapped["WorkspaceCollection"] = relationship(back_populates="items")


class WorkspaceBookmark(TimestampMixin, Base):
    """Saved bookmark for an entire paper or a specific page/chunk passage."""

    __tablename__ = "workspace_bookmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    bookmark_type: Mapped[str] = mapped_column(
        String(24), default="paper", index=True, nullable=False
    )
    chunk_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    passage_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    label: Mapped[str | None] = mapped_column(String(200), nullable=True)


class WorkspaceNote(TimestampMixin, Base):
    """Personal researcher note optionally attached to a paper and page number."""

    __tablename__ = "workspace_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    paper_id: Mapped[int | None] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)


class PaperReadingProgress(TimestampMixin, Base):
    """Tracks per-user reading status and page completion for each uploaded paper."""

    __tablename__ = "paper_reading_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "paper_id", name="uq_user_paper_reading_progress"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), default="to_read", nullable=False)
    current_page: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    total_pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
