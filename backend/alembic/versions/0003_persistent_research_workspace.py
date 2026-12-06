"""Add persistent research workspace tables and opportunity ownership timestamps.

Revision ID: 0003_persistent_workspace
Revises: 0002_agent_runs_trade_prov
Create Date: 2026-12-07 01:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_persistent_workspace"
down_revision: str | None = "0002_agent_runs_trade_prov"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create research_notes, pinned_evidence, compare_selections, and research_history."""
    with op.batch_alter_table("opportunities") as batch_op:
        batch_op.add_column(
            sa.Column(
                "owner_id",
                sa.String(length=120),
                nullable=False,
                server_default="default_workspace",
            )
        )
        batch_op.add_column(
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            )
        )
    op.create_index("ix_opportunities_owner_id", "opportunities", ["owner_id"])

    op.create_table(
        "research_notes",
        sa.Column("note_id", sa.String(length=120), primary_key=True),
        sa.Column("owner_id", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("pinned_finding_ids_json", sa.JSON(), nullable=False),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_research_notes_owner_id", "research_notes", ["owner_id"])
    op.create_index("ix_research_notes_opportunity_id", "research_notes", ["opportunity_id"])

    op.create_table(
        "pinned_evidence",
        sa.Column("pin_id", sa.String(length=120), primary_key=True),
        sa.Column("owner_id", sa.String(length=120), nullable=False),
        sa.Column(
            "finding_id",
            sa.String(length=120),
            sa.ForeignKey("evidence_findings.finding_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "finding_id", name="uq_pinned_owner_finding"),
    )
    op.create_index("ix_pinned_evidence_owner_id", "pinned_evidence", ["owner_id"])
    op.create_index("ix_pinned_evidence_finding_id", "pinned_evidence", ["finding_id"])

    op.create_table(
        "compare_selections",
        sa.Column("selection_id", sa.String(length=120), primary_key=True),
        sa.Column("owner_id", sa.String(length=120), nullable=False),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_id", "opportunity_id", name="uq_compare_owner_opp"),
    )
    op.create_index("ix_compare_selections_owner_id", "compare_selections", ["owner_id"])
    op.create_index(
        "ix_compare_selections_opportunity_id", "compare_selections", ["opportunity_id"]
    )

    op.create_table(
        "research_history",
        sa.Column("query_id", sa.String(length=120), primary_key=True),
        sa.Column("owner_id", sa.String(length=120), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("evidence_status", sa.String(length=32), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("citations_json", sa.JSON(), nullable=False),
        sa.Column("conflicting_claims_detected", sa.Boolean(), nullable=False),
        sa.Column("unknowns_noted_json", sa.JSON(), nullable=False),
        sa.Column("provider_used", sa.String(length=64), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_research_history_owner_id", "research_history", ["owner_id"])
    op.create_index("ix_research_history_opportunity_id", "research_history", ["opportunity_id"])


def downgrade() -> None:
    """Drop persistent research workspace tables and opportunity workspace columns."""
    op.drop_index("ix_research_history_opportunity_id", table_name="research_history")
    op.drop_index("ix_research_history_owner_id", table_name="research_history")
    op.drop_table("research_history")

    op.drop_index("ix_compare_selections_opportunity_id", table_name="compare_selections")
    op.drop_index("ix_compare_selections_owner_id", table_name="compare_selections")
    op.drop_table("compare_selections")

    op.drop_index("ix_pinned_evidence_finding_id", table_name="pinned_evidence")
    op.drop_index("ix_pinned_evidence_owner_id", table_name="pinned_evidence")
    op.drop_table("pinned_evidence")

    op.drop_index("ix_research_notes_opportunity_id", table_name="research_notes")
    op.drop_index("ix_research_notes_owner_id", table_name="research_notes")
    op.drop_table("research_notes")

    op.drop_index("ix_opportunities_owner_id", table_name="opportunities")
    with op.batch_alter_table("opportunities") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("created_at")
        batch_op.drop_column("owner_id")
