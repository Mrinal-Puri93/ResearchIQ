from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class PaperClaim(TimestampMixin, Base):
    """Extracted research claim linked to paper, page, and verified evidence passages."""

    __tablename__ = "paper_claims"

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
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(48), default="empirical", nullable=False)
    support_status: Mapped[str] = mapped_column(
        String(32), default="uncertain", index=True, nullable=False
    )
    confidence_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    evidence_passages_json: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, default=list, nullable=False
    )


class ContradictionAnalysisRun(TimestampMixin, Base):
    """Persisted cross-paper contradiction and experimental condition comparison."""

    __tablename__ = "contradiction_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    focus_topic: Mapped[str | None] = mapped_column(String(500), nullable=True)
    paper_ids_json: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    findings_json: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    citations_json: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, default=list, nullable=False
    )


class ReproducibilityReport(TimestampMixin, Base):
    """Extracted experimental setup, hyperparameters, code/dataset availability, and gaps per paper."""

    __tablename__ = "reproducibility_reports"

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
    reproducibility_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reproducibility_level: Mapped[str] = mapped_column(String(32), default="low", nullable=False)
    datasets_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    model_configs_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    hyperparameters_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    metrics_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    experimental_settings_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    missing_details_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    code_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    code_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    dataset_links_referenced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dataset_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, default=list, nullable=False
    )
