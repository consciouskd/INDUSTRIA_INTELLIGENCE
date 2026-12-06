"""Add agent_runs table and trade observation provenance/uniqueness constraints.

Revision ID: 0002_agent_runs_trade_prov
Revises: 0001_initial_canonical
Create Date: 2026-12-07 00:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_agent_runs_trade_prov"
down_revision: str | None = "0001_initial_canonical"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create agent_runs table and add provenance dates + unique key to trade_observations."""
    op.create_table(
        "agent_runs",
        sa.Column("run_id", sa.String(length=120), primary_key=True),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("agent_name", sa.String(length=120), nullable=False),
        sa.Column("charter_summary", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("provider_used", sa.String(length=64), nullable=False),
        sa.Column("source_mode", sa.String(length=64), nullable=False),
        sa.Column("observations_ingested", sa.Integer(), nullable=False),
        sa.Column("findings_emitted", sa.Integer(), nullable=False),
        sa.Column("warnings_json", sa.JSON(), nullable=False),
        sa.Column("audit_event_id", sa.String(length=120), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_agent_runs_agent_id", "agent_runs", ["agent_id"])

    with op.batch_alter_table("trade_observations") as batch_op:
        batch_op.add_column(sa.Column("publication_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_unique_constraint(
            "uq_trade_obs_natural_key",
            ["hs_code", "period", "origin_country", "is_illustrative"],
        )


def downgrade() -> None:
    """Revert agent_runs and trade_observations provenance/uniqueness additions."""
    with op.batch_alter_table("trade_observations") as batch_op:
        batch_op.drop_constraint("uq_trade_obs_natural_key", type_="unique")
        batch_op.drop_column("retrieved_at")
        batch_op.drop_column("publication_date")

    op.drop_index("ix_agent_runs_agent_id", table_name="agent_runs")
    op.drop_table("agent_runs")
