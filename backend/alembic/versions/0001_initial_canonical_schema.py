"""Initial canonical domain schema aligned with Specification v1.1.

Revision ID: 0001_initial_canonical
Revises:
Create Date: 2026-12-04 02:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001_initial_canonical"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create canonical evidence, trade, process, opportunity, financial, and audit tables."""
    op.create_table(
        "source_records",
        sa.Column("source_id", sa.String(length=120), primary_key=True),
        sa.Column("canonical_url", sa.Text(), nullable=False, unique=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("publisher", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=100), nullable=False),
        sa.Column("cadence", sa.String(length=32), nullable=False),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(length=128), nullable=True),
        sa.Column("license_notes", sa.Text(), nullable=True),
        sa.Column("quality_tier", sa.String(length=64), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=False),
    )

    op.create_table(
        "canonical_entities",
        sa.Column("entity_id", sa.String(length=120), primary_key=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("canonical_name", sa.String(length=255), nullable=False),
        sa.Column("canonical_code", sa.String(length=120), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
    )
    op.create_index("ix_canonical_entities_entity_type", "canonical_entities", ["entity_type"])
    op.create_index(
        "ix_canonical_entities_canonical_name", "canonical_entities", ["canonical_name"]
    )
    op.create_index(
        "ix_canonical_entities_canonical_code", "canonical_entities", ["canonical_code"]
    )

    op.create_table(
        "entity_aliases",
        sa.Column("alias_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "entity_id",
            sa.String(length=120),
            sa.ForeignKey("canonical_entities.entity_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("alias_text", sa.String(length=255), nullable=False, unique=True),
    )
    op.create_index("ix_entity_aliases_entity_id", "entity_aliases", ["entity_id"])
    op.create_index("ix_entity_aliases_alias_text", "entity_aliases", ["alias_text"])

    op.create_table(
        "opportunities",
        sa.Column("opportunity_id", sa.String(length=120), primary_key=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("sector", sa.String(length=120), nullable=False),
        sa.Column("corridor", sa.String(length=255), nullable=False),
        sa.Column("problem_statement", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("primary_hs_codes_json", sa.JSON(), nullable=False),
        sa.Column("trl_scale", sa.String(length=32), nullable=False),
        sa.Column("needs_human_review", sa.Boolean(), nullable=False),
        sa.Column("unknowns_json", sa.JSON(), nullable=False),
        sa.Column("validation_checklist_json", sa.JSON(), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_opportunities_sector", "opportunities", ["sector"])

    op.create_table(
        "evidence_findings",
        sa.Column("finding_id", sa.String(length=120), primary_key=True),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=120), nullable=False),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("geography", sa.String(length=120), nullable=False),
        sa.Column("entity_ids", sa.JSON(), nullable=False),
        sa.Column("claim_type", sa.String(length=64), nullable=False),
        sa.Column("claim", sa.Text(), nullable=False),
        sa.Column("value_text", sa.String(length=120), nullable=True),
        sa.Column("unit", sa.String(length=64), nullable=True),
        sa.Column("period", sa.String(length=64), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column(
            "source_id",
            sa.String(length=120),
            sa.ForeignKey("source_records.source_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("evidence_excerpt_or_location", sa.Text(), nullable=False),
        sa.Column("source_quality", sa.String(length=120), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("confidence_rationale", sa.Text(), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("conflicts_json", sa.JSON(), nullable=False),
        sa.Column("next_validation_step", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_evidence_findings_agent_id", "evidence_findings", ["agent_id"])
    op.create_index("ix_evidence_findings_run_id", "evidence_findings", ["run_id"])
    op.create_index("ix_evidence_findings_opportunity_id", "evidence_findings", ["opportunity_id"])
    op.create_index("ix_evidence_findings_source_id", "evidence_findings", ["source_id"])

    op.create_table(
        "trade_observations",
        sa.Column("observation_id", sa.String(length=120), primary_key=True),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("hs_code", sa.String(length=32), nullable=False),
        sa.Column("hs_revision", sa.String(length=32), nullable=False),
        sa.Column("commodity_name", sa.String(length=255), nullable=False),
        sa.Column("period", sa.String(length=32), nullable=False),
        sa.Column("origin_country", sa.String(length=120), nullable=False),
        sa.Column("is_china", sa.Boolean(), nullable=False),
        sa.Column("import_value_usd", sa.Float(), nullable=True),
        sa.Column("import_value_inr_crore", sa.Float(), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=True),
        sa.Column("quantity_unit", sa.String(length=64), nullable=True),
        sa.Column("china_share_pct", sa.Float(), nullable=True),
        sa.Column("yoy_growth_pct", sa.Float(), nullable=True),
        sa.Column("policy_levers_json", sa.JSON(), nullable=False),
        sa.Column(
            "source_id",
            sa.String(length=120),
            sa.ForeignKey("source_records.source_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
    )
    op.create_index(
        "ix_trade_observations_opportunity_id", "trade_observations", ["opportunity_id"]
    )
    op.create_index("ix_trade_observations_hs_code", "trade_observations", ["hs_code"])
    op.create_index("ix_trade_observations_period", "trade_observations", ["period"])
    op.create_index("ix_trade_observations_source_id", "trade_observations", ["source_id"])

    op.create_table(
        "process_routes",
        sa.Column("route_id", sa.String(length=120), primary_key=True),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("material_name", sa.String(length=255), nullable=False),
        sa.Column("route_name", sa.String(length=255), nullable=False),
        sa.Column("trl_scale", sa.String(length=32), nullable=False),
        sa.Column("trl_level", sa.Integer(), nullable=True),
        sa.Column("feedstock_basis", sa.Text(), nullable=False),
        sa.Column("recovery_definition", sa.Text(), nullable=False),
        sa.Column("stages_json", sa.JSON(), nullable=False),
        sa.Column(
            "source_id",
            sa.String(length=120),
            sa.ForeignKey("source_records.source_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_process_routes_opportunity_id", "process_routes", ["opportunity_id"])
    op.create_index("ix_process_routes_source_id", "process_routes", ["source_id"])

    op.create_table(
        "opportunity_scores",
        sa.Column("score_id", sa.String(length=120), primary_key=True),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("score_model_version", sa.String(length=64), nullable=False),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attractiveness_score", sa.Float(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("missing_core_dimensions", sa.Integer(), nullable=False),
        sa.Column("missing_total_dimensions", sa.Integer(), nullable=False),
        sa.Column("blocking_risk_flags_json", sa.JSON(), nullable=False),
        sa.Column("dimensions_json", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_opportunity_scores_opportunity_id", "opportunity_scores", ["opportunity_id"]
    )

    op.create_table(
        "financial_scenarios",
        sa.Column("scenario_id", sa.String(length=120), primary_key=True),
        sa.Column(
            "opportunity_id",
            sa.String(length=120),
            sa.ForeignKey("opportunities.opportunity_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scenario_name", sa.String(length=255), nullable=False),
        sa.Column("currency_basis", sa.String(length=64), nullable=False),
        sa.Column("horizon_years", sa.Integer(), nullable=False),
        sa.Column("sourced_benchmarks_json", sa.JSON(), nullable=False),
        sa.Column("user_inputs_json", sa.JSON(), nullable=False),
        sa.Column("deterministic_outputs_json", sa.JSON(), nullable=False),
        sa.Column("required_measurements_json", sa.JSON(), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
    )
    op.create_index(
        "ix_financial_scenarios_opportunity_id", "financial_scenarios", ["opportunity_id"]
    )

    op.create_table(
        "audit_events",
        sa.Column("event_id", sa.String(length=120), primary_key=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=120), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=120), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_entity_type", "audit_events", ["entity_type"])
    op.create_index("ix_audit_events_entity_id", "audit_events", ["entity_id"])


def downgrade() -> None:
    """Drop all canonical schema tables in reverse dependency order."""
    op.drop_table("audit_events")
    op.drop_table("financial_scenarios")
    op.drop_table("opportunity_scores")
    op.drop_table("process_routes")
    op.drop_table("trade_observations")
    op.drop_table("evidence_findings")
    op.drop_table("opportunities")
    op.drop_table("entity_aliases")
    op.drop_table("canonical_entities")
    op.drop_table("source_records")
