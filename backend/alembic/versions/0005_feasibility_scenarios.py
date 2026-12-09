"""Extend financial_scenarios for Phase 4 deterministic Feasibility Lab persistence.

Revision ID: 0005_feasibility_scenarios
Revises: 0004_canonical_graph_routes
Create Date: 2026-12-09 13:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_feasibility_scenarios"
down_revision: str | None = "0004_canonical_graph_routes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add ownership, structured inputs, cash-flow schedule, sensitivity, and timestamps."""
    with op.batch_alter_table("financial_scenarios") as batch_op:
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
                "evaluation_status",
                sa.String(length=32),
                nullable=False,
                server_default="insufficient_data",
            )
        )
        batch_op.add_column(
            sa.Column("inputs_json", sa.JSON(), nullable=False, server_default="{}")
        )
        batch_op.add_column(
            sa.Column("cashflow_schedule_json", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(
            sa.Column("sensitivity_json", sa.JSON(), nullable=False, server_default="{}")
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

    op.create_index("ix_financial_scenarios_owner_id", "financial_scenarios", ["owner_id"])


def downgrade() -> None:
    """Remove Phase 4 Feasibility Lab extension columns cleanly."""
    op.drop_index("ix_financial_scenarios_owner_id", table_name="financial_scenarios")
    with op.batch_alter_table("financial_scenarios") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("created_at")
        batch_op.drop_column("sensitivity_json")
        batch_op.drop_column("cashflow_schedule_json")
        batch_op.drop_column("inputs_json")
        batch_op.drop_column("evaluation_status")
        batch_op.drop_column("owner_id")
