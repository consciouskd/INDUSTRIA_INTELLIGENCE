"""Extend process_routes and add material_market_links for Agents 2 & 3 canonical graph.

Revision ID: 0004_canonical_graph_routes
Revises: 0003_persistent_workspace
Create Date: 2026-12-07 01:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_canonical_graph_routes"
down_revision: str | None = "0003_persistent_workspace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add rich process-route metadata columns and material_market_links table."""
    with op.batch_alter_table("process_routes") as batch_op:
        batch_op.add_column(sa.Column("agent_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("run_id", sa.String(length=120), nullable=True))
        batch_op.add_column(
            sa.Column(
                "route_category",
                sa.String(length=32),
                nullable=False,
                server_default="recycling",
            )
        )
        batch_op.add_column(
            sa.Column("entity_ids_json", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(
            sa.Column("reagents_json", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(
            sa.Column("machinery_json", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(sa.Column("emissions_effluent_notes", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("capex_basis_json", sa.JSON(), nullable=False, server_default="{}")
        )
        batch_op.add_column(
            sa.Column("opex_basis_json", sa.JSON(), nullable=False, server_default="{}")
        )
        batch_op.add_column(sa.Column("boundary_notes", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True)
        )

    op.create_index("ix_process_routes_agent_id", "process_routes", ["agent_id"])
    op.create_index("ix_process_routes_run_id", "process_routes", ["run_id"])

    op.create_table(
        "material_market_links",
        sa.Column("link_id", sa.String(length=120), primary_key=True),
        sa.Column("corridor_id", sa.String(length=120), nullable=False),
        sa.Column(
            "from_entity_id",
            sa.String(length=120),
            sa.ForeignKey("canonical_entities.entity_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "to_entity_id",
            sa.String(length=120),
            sa.ForeignKey("canonical_entities.entity_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relationship_type", sa.String(length=64), nullable=False),
        sa.Column("stage_order", sa.Integer(), nullable=False),
        sa.Column("stage_label", sa.String(length=160), nullable=False),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=120), nullable=False),
        sa.Column(
            "route_id",
            sa.String(length=120),
            sa.ForeignKey("process_routes.route_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "source_id",
            sa.String(length=120),
            sa.ForeignKey("source_records.source_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("finding_ids_json", sa.JSON(), nullable=False),
        sa.Column("claim_type", sa.String(length=64), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("assumptions_json", sa.JSON(), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
        sa.UniqueConstraint(
            "corridor_id",
            "from_entity_id",
            "to_entity_id",
            "relationship_type",
            "is_illustrative",
            name="uq_material_link_natural_key",
        ),
    )
    op.create_index(
        "ix_material_market_links_corridor_id", "material_market_links", ["corridor_id"]
    )
    op.create_index(
        "ix_material_market_links_from_entity_id", "material_market_links", ["from_entity_id"]
    )
    op.create_index(
        "ix_material_market_links_to_entity_id", "material_market_links", ["to_entity_id"]
    )
    op.create_index(
        "ix_material_market_links_relationship_type",
        "material_market_links",
        ["relationship_type"],
    )
    op.create_index("ix_material_market_links_agent_id", "material_market_links", ["agent_id"])
    op.create_index("ix_material_market_links_run_id", "material_market_links", ["run_id"])
    op.create_index("ix_material_market_links_route_id", "material_market_links", ["route_id"])
    op.create_index(
        "ix_material_market_links_opportunity_id", "material_market_links", ["opportunity_id"]
    )
    op.create_index("ix_material_market_links_source_id", "material_market_links", ["source_id"])


def downgrade() -> None:
    """Drop material_market_links and revert additive columns on process_routes."""
    op.drop_index("ix_material_market_links_source_id", table_name="material_market_links")
    op.drop_index("ix_material_market_links_opportunity_id", table_name="material_market_links")
    op.drop_index("ix_material_market_links_route_id", table_name="material_market_links")
    op.drop_index("ix_material_market_links_run_id", table_name="material_market_links")
    op.drop_index("ix_material_market_links_agent_id", table_name="material_market_links")
    op.drop_index("ix_material_market_links_relationship_type", table_name="material_market_links")
    op.drop_index("ix_material_market_links_to_entity_id", table_name="material_market_links")
    op.drop_index("ix_material_market_links_from_entity_id", table_name="material_market_links")
    op.drop_index("ix_material_market_links_corridor_id", table_name="material_market_links")
    op.drop_table("material_market_links")

    op.drop_index("ix_process_routes_run_id", table_name="process_routes")
    op.drop_index("ix_process_routes_agent_id", table_name="process_routes")
    with op.batch_alter_table("process_routes") as batch_op:
        batch_op.drop_column("last_verified_at")
        batch_op.drop_column("boundary_notes")
        batch_op.drop_column("opex_basis_json")
        batch_op.drop_column("capex_basis_json")
        batch_op.drop_column("emissions_effluent_notes")
        batch_op.drop_column("machinery_json")
        batch_op.drop_column("reagents_json")
        batch_op.drop_column("entity_ids_json")
        batch_op.drop_column("route_category")
        batch_op.drop_column("run_id")
        batch_op.drop_column("agent_id")
