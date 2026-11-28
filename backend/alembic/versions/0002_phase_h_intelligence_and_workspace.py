"""Add Phase H intelligence and personal research workspace tables.

Revision ID: 0002_phase_h_intelligence
Revises: 0001_initial_schema
Create Date: 2026-11-27 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_phase_h_intelligence"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "paper_claims",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("claim_type", sa.String(length=48), nullable=False),
        sa.Column("support_status", sa.String(length=32), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_name", sa.String(length=120), nullable=True),
        sa.Column("evidence_passages_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_paper_claims_user_id", "paper_claims", ["user_id"])
    op.create_index("ix_paper_claims_paper_id", "paper_claims", ["paper_id"])
    op.create_index("ix_paper_claims_support_status", "paper_claims", ["support_status"])

    op.create_table(
        "contradiction_analyses",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("focus_topic", sa.String(length=500), nullable=True),
        sa.Column("paper_ids_json", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("findings_json", sa.JSON(), nullable=False),
        sa.Column("citations_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_contradiction_analyses_user_id", "contradiction_analyses", ["user_id"])

    op.create_table(
        "reproducibility_reports",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reproducibility_score", sa.Float(), nullable=False),
        sa.Column("reproducibility_level", sa.String(length=32), nullable=False),
        sa.Column("datasets_json", sa.JSON(), nullable=False),
        sa.Column("model_configs_json", sa.JSON(), nullable=False),
        sa.Column("hyperparameters_json", sa.JSON(), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.Column("experimental_settings_json", sa.JSON(), nullable=False),
        sa.Column("missing_details_json", sa.JSON(), nullable=False),
        sa.Column("code_available", sa.Boolean(), nullable=False),
        sa.Column("code_reference", sa.Text(), nullable=True),
        sa.Column("dataset_links_referenced", sa.Boolean(), nullable=False),
        sa.Column("dataset_reference", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("citations_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reproducibility_reports_user_id", "reproducibility_reports", ["user_id"])
    op.create_index("ix_reproducibility_reports_paper_id", "reproducibility_reports", ["paper_id"])

    op.create_table(
        "workspace_collections",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("color", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_collections_user_id", "workspace_collections", ["user_id"])

    op.create_table(
        "workspace_collection_papers",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "collection_id",
            sa.Integer(),
            sa.ForeignKey("workspace_collections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("collection_id", "paper_id", name="uq_collection_paper"),
    )

    op.create_table(
        "workspace_bookmarks",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bookmark_type", sa.String(length=24), nullable=False),
        sa.Column("chunk_id", sa.String(length=128), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_name", sa.String(length=120), nullable=True),
        sa.Column("passage_text", sa.Text(), nullable=True),
        sa.Column("label", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_bookmarks_user_id", "workspace_bookmarks", ["user_id"])
    op.create_index("ix_workspace_bookmarks_paper_id", "workspace_bookmarks", ["paper_id"])

    op.create_table(
        "workspace_notes",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_notes_user_id", "workspace_notes", ["user_id"])

    op.create_table(
        "paper_reading_progress",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_page", sa.Integer(), nullable=False),
        sa.Column("total_pages", sa.Integer(), nullable=True),
        sa.Column("progress_percent", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "paper_id", name="uq_user_paper_reading_progress"),
    )
    op.create_index("ix_paper_reading_progress_user_id", "paper_reading_progress", ["user_id"])


def downgrade() -> None:
    for table in (
        "paper_reading_progress",
        "workspace_notes",
        "workspace_bookmarks",
        "workspace_collection_papers",
        "workspace_collections",
        "reproducibility_reports",
        "contradiction_analyses",
        "paper_claims",
    ):
        op.drop_table(table)
