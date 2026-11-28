from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class ResearchConversation(TimestampMixin, Base):
    """Multi-turn research Q&A conversation scoped to selected or all papers."""

    __tablename__ = "research_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    paper_ids_json: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)

    messages: Mapped[list["ResearchMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ResearchMessage.id",
    )


class ResearchMessage(TimestampMixin, Base):
    """Single user prompt or grounded AI response with citations and evidence."""

    __tablename__ = "research_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("research_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text, nullable=False)
    insufficient_evidence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    citations_json: Mapped[list[dict[str, object]] | None] = mapped_column(JSON, nullable=True)
    evidence_json: Mapped[list[dict[str, object]] | None] = mapped_column(JSON, nullable=True)
    pipeline_trace_json: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    conversation: Mapped["ResearchConversation"] = relationship(back_populates="messages")
