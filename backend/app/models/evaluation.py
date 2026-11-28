from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class EvaluationRun(TimestampMixin, Base):
    """Persisted RAG and retrieval architecture benchmark run."""

    __tablename__ = "evaluation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    top_k: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    architectures_json: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    ragas_status: Mapped[str] = mapped_column(String(64), default="skipped", nullable=False)
    results_json: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    dataset_json: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
