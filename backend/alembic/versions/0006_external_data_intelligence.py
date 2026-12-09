"""Add External Source Registry, HS Concordance, Policy & Trade normalization columns.

Revision ID: 0006_external_data_intel
Revises: 0005_feasibility_scenarios
Create Date: 2026-12-09 23:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_external_data_intel"
down_revision: str | None = "0005_feasibility_scenarios"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create registry, sync runs, HS catalog, policy tables and extend provenance/trade."""
    with op.batch_alter_table("source_records") as batch_op:
        batch_op.add_column(
            sa.Column(
                "access_mechanism",
                sa.String(length=64),
                nullable=False,
                server_default="curated_fixture",
            )
        )
        batch_op.add_column(
            sa.Column(
                "license_classification",
                sa.String(length=64),
                nullable=False,
                server_default="open_public",
            )
        )
        batch_op.add_column(
            sa.Column("access_restriction_note", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("sync_cursor_json", sa.JSON(), nullable=False, server_default="{}")
        )
        batch_op.add_column(
            sa.Column(
                "last_sync_status",
                sa.String(length=32),
                nullable=False,
                server_default="ready",
            )
        )

    with op.batch_alter_table("trade_observations") as batch_op:
        batch_op.add_column(
            sa.Column(
                "frequency",
                sa.String(length=16),
                nullable=False,
                server_default="annual",
            )
        )
        batch_op.add_column(
            sa.Column(
                "flow_direction",
                sa.String(length=16),
                nullable=False,
                server_default="import",
            )
        )
        batch_op.add_column(sa.Column("partner_code", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("normalized_qty_tonnes", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("unit_value_usd_per_t", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("fx_rate_used", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("fx_source_id", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("mirror_reported_usd", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("mirror_gap_pct", sa.Float(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "access_mechanism",
                sa.String(length=64),
                nullable=False,
                server_default="curated_fixture",
            )
        )
        batch_op.add_column(
            sa.Column("transformation_log_json", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.drop_constraint("uq_trade_obs_natural_key", type_="unique")
        batch_op.create_unique_constraint(
            "uq_trade_obs_natural_key",
            [
                "hs_code",
                "period",
                "origin_country",
                "flow_direction",
                "frequency",
                "is_illustrative",
            ],
        )

    op.create_index("ix_trade_observations_frequency", "trade_observations", ["frequency"])
    op.create_index(
        "ix_trade_observations_flow_direction", "trade_observations", ["flow_direction"]
    )

    op.create_table(
        "external_source_registry",
        sa.Column("source_key", sa.String(length=120), primary_key=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("domain", sa.String(length=64), nullable=False),
        sa.Column("authority", sa.String(length=255), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("access_mechanism", sa.String(length=64), nullable=False),
        sa.Column("license_classification", sa.String(length=64), nullable=False),
        sa.Column("auth_env_var", sa.String(length=120), nullable=True),
        sa.Column("cadence", sa.String(length=32), nullable=False),
        sa.Column("rate_limit_spec", sa.String(length=255), nullable=False),
        sa.Column("access_restriction_note", sa.Text(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_status", sa.String(length=32), nullable=False),
        sa.Column("last_sync_summary", sa.Text(), nullable=False),
        sa.Column("cursor_state_json", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_external_source_registry_domain", "external_source_registry", ["domain"])

    op.create_table(
        "external_sync_runs",
        sa.Column("sync_run_id", sa.String(length=120), primary_key=True),
        sa.Column(
            "source_key",
            sa.String(length=120),
            sa.ForeignKey("external_source_registry.source_key", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("endpoint_or_file", sa.Text(), nullable=False),
        sa.Column("access_mechanism", sa.String(length=64), nullable=False),
        sa.Column("query_params_json", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column("records_fetched", sa.Integer(), nullable=False),
        sa.Column("records_upserted", sa.Integer(), nullable=False),
        sa.Column("warnings_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_external_sync_runs_source_key", "external_sync_runs", ["source_key"])

    op.create_table(
        "hs_concordance_catalog",
        sa.Column("hs_code_8", sa.String(length=32), primary_key=True),
        sa.Column("hs6_code", sa.String(length=16), nullable=False),
        sa.Column("sector_vertical", sa.String(length=64), nullable=False),
        sa.Column("commodity_label", sa.String(length=255), nullable=False),
        sa.Column("hs2022_code", sa.String(length=32), nullable=False),
        sa.Column("hs2017_code", sa.String(length=32), nullable=True),
        sa.Column("hs2012_code", sa.String(length=32), nullable=True),
        sa.Column("split_merge_flag", sa.String(length=32), nullable=False),
        sa.Column("concordance_note", sa.Text(), nullable=False),
        sa.Column("application_label", sa.String(length=255), nullable=False),
        sa.Column("buyer_sector_label", sa.String(length=255), nullable=False),
        sa.Column("policy_levers_json", sa.JSON(), nullable=False),
        sa.Column("opportunity_id", sa.String(length=120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_hs_concordance_catalog_hs6", "hs_concordance_catalog", ["hs6_code"])
    op.create_index(
        "ix_hs_concordance_catalog_vertical", "hs_concordance_catalog", ["sector_vertical"]
    )

    op.create_table(
        "policy_regulations",
        sa.Column("regulation_id", sa.String(length=120), primary_key=True),
        sa.Column("authority", sa.String(length=64), nullable=False),
        sa.Column("instrument_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("notification_ref", sa.String(length=120), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("hs_codes_json", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("obligation_or_rate", sa.Text(), nullable=False),
        sa.Column(
            "source_id",
            sa.String(length=120),
            sa.ForeignKey("source_records.source_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("access_mechanism", sa.String(length=64), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_policy_regulations_authority", "policy_regulations", ["authority"])
    op.create_index("ix_policy_regulations_type", "policy_regulations", ["instrument_type"])
    op.create_index("ix_policy_regulations_source", "policy_regulations", ["source_id"])


def downgrade() -> None:
    """Revert External Data Intelligence schema additions cleanly."""
    op.drop_index("ix_policy_regulations_source", table_name="policy_regulations")
    op.drop_index("ix_policy_regulations_type", table_name="policy_regulations")
    op.drop_index("ix_policy_regulations_authority", table_name="policy_regulations")
    op.drop_table("policy_regulations")

    op.drop_index("ix_hs_concordance_catalog_vertical", table_name="hs_concordance_catalog")
    op.drop_index("ix_hs_concordance_catalog_hs6", table_name="hs_concordance_catalog")
    op.drop_table("hs_concordance_catalog")

    op.drop_index("ix_external_sync_runs_source_key", table_name="external_sync_runs")
    op.drop_table("external_sync_runs")

    op.drop_index("ix_external_source_registry_domain", table_name="external_source_registry")
    op.drop_table("external_source_registry")

    op.drop_index("ix_trade_observations_flow_direction", table_name="trade_observations")
    op.drop_index("ix_trade_observations_frequency", table_name="trade_observations")

    with op.batch_alter_table("trade_observations") as batch_op:
        batch_op.drop_constraint("uq_trade_obs_natural_key", type_="unique")
        batch_op.create_unique_constraint(
            "uq_trade_obs_natural_key",
            ["hs_code", "period", "origin_country", "is_illustrative"],
        )
        batch_op.drop_column("transformation_log_json")
        batch_op.drop_column("access_mechanism")
        batch_op.drop_column("mirror_gap_pct")
        batch_op.drop_column("mirror_reported_usd")
        batch_op.drop_column("fx_source_id")
        batch_op.drop_column("fx_rate_used")
        batch_op.drop_column("unit_value_usd_per_t")
        batch_op.drop_column("normalized_qty_tonnes")
        batch_op.drop_column("partner_code")
        batch_op.drop_column("flow_direction")
        batch_op.drop_column("frequency")

    with op.batch_alter_table("source_records") as batch_op:
        batch_op.drop_column("last_sync_status")
        batch_op.drop_column("sync_cursor_json")
        batch_op.drop_column("access_restriction_note")
        batch_op.drop_column("license_classification")
        batch_op.drop_column("access_mechanism")
