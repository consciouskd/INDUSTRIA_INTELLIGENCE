"""Canonical SQLAlchemy 2.0 ORM models aligned with Specification v1.1."""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def utc_now() -> datetime:
    """Timezone-aware UTC timestamp helper."""
    return datetime.now(UTC)


class SourceRecordORM(Base):
    """Canonical provenance record for every external or fixture claim."""

    __tablename__ = "source_records"

    source_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    publisher: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(100), nullable=False)
    cadence: Mapped[str] = mapped_column(String(32), nullable=False, default="monthly")
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    license_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_tier: Mapped[str] = mapped_column(String(64), nullable=False)
    limitations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    access_mechanism: Mapped[str] = mapped_column(
        String(64), nullable=False, default="curated_fixture"
    )
    license_classification: Mapped[str] = mapped_column(
        String(64), nullable=False, default="open_public"
    )
    access_restriction_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    sync_cursor_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    last_sync_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ready")


class CanonicalEntityORM(Base):
    """Relational core entity (HSCode, Material, Product, ProcessRoute, Cluster, Policy)."""

    __tablename__ = "canonical_entities"

    entity_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    canonical_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    canonical_code: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class EntityAliasORM(Base):
    """Maps synonym strings, chemical names, or codes to a single canonical entity ID."""

    __tablename__ = "entity_aliases"

    alias_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("canonical_entities.entity_id", ondelete="CASCADE"), index=True
    )
    alias_text: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)


class EvidenceFindingORM(Base):
    """Structured research finding linked to a canonical source."""

    __tablename__ = "evidence_findings"

    finding_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    opportunity_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    geography: Mapped[str] = mapped_column(String(120), nullable=False, default="India")
    entity_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    claim_type: Mapped[str] = mapped_column(String(64), nullable=False)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    value_text: Mapped[str | None] = mapped_column(String(120), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("source_records.source_id", ondelete="RESTRICT"), index=True
    )
    evidence_excerpt_or_location: Mapped[str] = mapped_column(Text, nullable=False)
    source_quality: Mapped[str] = mapped_column(String(120), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str] = mapped_column(Text, nullable=False)
    conflicts_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    next_validation_step: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="needs_validation")
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TradeObservationORM(Base):
    """HS-coded Indian trade observation distinguishing origin, flow direction & frequency."""

    __tablename__ = "trade_observations"
    __table_args__ = (
        UniqueConstraint(
            "hs_code",
            "period",
            "origin_country",
            "flow_direction",
            "frequency",
            "is_illustrative",
            name="uq_trade_obs_natural_key",
        ),
    )

    observation_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    opportunity_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"), index=True
    )
    hs_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    hs_revision: Mapped[str] = mapped_column(String(32), nullable=False)
    commodity_name: Mapped[str] = mapped_column(String(255), nullable=False)
    period: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    frequency: Mapped[str] = mapped_column(String(16), nullable=False, default="annual", index=True)
    flow_direction: Mapped[str] = mapped_column(
        String(16), nullable=False, default="import", index=True
    )
    origin_country: Mapped[str] = mapped_column(String(120), nullable=False)
    partner_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_china: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    import_value_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    import_value_inr_crore: Mapped[float | None] = mapped_column(Float, nullable=True)
    quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    quantity_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalized_qty_tonnes: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit_value_usd_per_t: Mapped[float | None] = mapped_column(Float, nullable=True)
    fx_rate_used: Mapped[float | None] = mapped_column(Float, nullable=True)
    fx_source_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    mirror_reported_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    mirror_gap_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    access_mechanism: Mapped[str] = mapped_column(
        String(64), nullable=False, default="curated_fixture"
    )
    transformation_log_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    china_share_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    yoy_growth_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    policy_levers_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("source_records.source_id", ondelete="RESTRICT"), index=True
    )
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ProcessRouteORM(Base):
    """Recycling or manufacturing process route with explicit TRL and mass-balance basis."""

    __tablename__ = "process_routes"

    route_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    opportunity_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"), index=True
    )
    agent_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    route_category: Mapped[str] = mapped_column(
        String(32), nullable=False, default="recycling"
    )
    material_name: Mapped[str] = mapped_column(String(255), nullable=False)
    route_name: Mapped[str] = mapped_column(String(255), nullable=False)
    trl_scale: Mapped[str] = mapped_column(String(32), nullable=False)
    trl_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feedstock_basis: Mapped[str] = mapped_column(Text, nullable=False)
    recovery_definition: Mapped[str] = mapped_column(Text, nullable=False)
    stages_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    entity_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    reagents_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    machinery_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    emissions_effluent_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    capex_basis_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    opex_basis_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    boundary_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("source_records.source_id", ondelete="RESTRICT"), index=True
    )
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MaterialMarketLinkORM(Base):
    """Typed, evidence-linked Material-to-Market relationship connecting Agents 1, 2, and 3."""

    __tablename__ = "material_market_links"
    __table_args__ = (
        UniqueConstraint(
            "corridor_id",
            "from_entity_id",
            "to_entity_id",
            "relationship_type",
            "is_illustrative",
            name="uq_material_link_natural_key",
        ),
    )

    link_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    corridor_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    from_entity_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("canonical_entities.entity_id", ondelete="CASCADE"), index=True
    )
    to_entity_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("canonical_entities.entity_id", ondelete="CASCADE"), index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stage_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    stage_label: Mapped[str] = mapped_column(String(160), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    route_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("process_routes.route_id", ondelete="SET NULL"), index=True
    )
    opportunity_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"), index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("source_records.source_id", ondelete="RESTRICT"), index=True
    )
    finding_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    claim_type: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    assumptions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class OpportunityORM(Base):
    """Candidate industrial opportunity linking trade, technology, economics, and risks."""

    __tablename__ = "opportunities"

    opportunity_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    sector: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    corridor: Mapped[str] = mapped_column(String(255), nullable=False)
    problem_statement: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    primary_hs_codes_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    trl_scale: Mapped[str] = mapped_column(String(32), nullable=False)
    needs_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    unknowns_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    validation_checklist_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    owner_id: Mapped[str] = mapped_column(
        String(120), nullable=False, default="default_workspace", index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class OpportunityScoreORM(Base):
    """Versioned 9-dimension score snapshot separated from raw evidence."""

    __tablename__ = "opportunity_scores"

    score_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    opportunity_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="CASCADE"), index=True
    )
    score_model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    attractiveness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    missing_core_dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_total_dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    blocking_risk_flags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    dimensions_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )


class FinancialScenarioORM(Base):
    """Named financial scenario keeping benchmark, user input, and deterministic output separate."""

    __tablename__ = "financial_scenarios"

    scenario_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    opportunity_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[str] = mapped_column(
        String(120), nullable=False, default="default_workspace", index=True
    )
    scenario_name: Mapped[str] = mapped_column(String(255), nullable=False)
    currency_basis: Mapped[str] = mapped_column(String(64), nullable=False)
    horizon_years: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    evaluation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="insufficient_data"
    )
    sourced_benchmarks_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    user_inputs_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    inputs_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    deterministic_outputs_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    cashflow_schedule_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    sensitivity_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    required_measurements_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class AuditEventORM(Base):
    """Immutable audit log for findings, score updates, and human approvals."""

    __tablename__ = "audit_events"

    event_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class AgentRunRecordORM(Base):
    """Persistent execution trail for runtime research agents."""

    __tablename__ = "agent_runs"

    run_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    charter_summary: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    provider_used: Mapped[str] = mapped_column(String(64), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    observations_ingested: Mapped[int] = mapped_column(Integer, nullable=False)
    findings_emitted: Mapped[int] = mapped_column(Integer, nullable=False)
    warnings_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    audit_event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ResearchNoteORM(Base):
    """Persistent user research note linked to pinned findings and/or opportunities."""

    __tablename__ = "research_notes"

    note_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    owner_id: Mapped[str] = mapped_column(
        String(120), nullable=False, default="default_workspace", index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    pinned_finding_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    opportunity_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"), index=True
    )
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class PinnedEvidenceORM(Base):
    """Persistent pinned evidence finding within a research workspace."""

    __tablename__ = "pinned_evidence"
    __table_args__ = (
        UniqueConstraint("owner_id", "finding_id", name="uq_pinned_owner_finding"),
    )

    pin_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    owner_id: Mapped[str] = mapped_column(
        String(120), nullable=False, default="default_workspace", index=True
    )
    finding_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("evidence_findings.finding_id", ondelete="CASCADE"), index=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class CompareSelectionORM(Base):
    """Persistent side-by-side Opportunity Explorer compare selection."""

    __tablename__ = "compare_selections"
    __table_args__ = (
        UniqueConstraint("owner_id", "opportunity_id", name="uq_compare_owner_opp"),
    )

    selection_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    owner_id: Mapped[str] = mapped_column(
        String(120), nullable=False, default="default_workspace", index=True
    )
    opportunity_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ResearchHistoryORM(Base):
    """Persistent Research Canvas / Ask Industria Q&A log."""

    __tablename__ = "research_history"

    query_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    owner_id: Mapped[str] = mapped_column(
        String(120), nullable=False, default="default_workspace", index=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    opportunity_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("opportunities.opportunity_id", ondelete="SET NULL"), index=True
    )
    evidence_status: Mapped[str] = mapped_column(String(32), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    conflicting_claims_detected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    unknowns_noted_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    provider_used: Mapped[str] = mapped_column(String(64), nullable=False)
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ExternalSourceRegistryORM(Base):
    """Canonical external source governance entry with access mechanism & licensing bounds."""

    __tablename__ = "external_source_registry"

    source_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    domain: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    authority: Mapped[str] = mapped_column(String(255), nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    access_mechanism: Mapped[str] = mapped_column(String(64), nullable=False)
    license_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    auth_env_var: Mapped[str | None] = mapped_column(String(120), nullable=True)
    cadence: Mapped[str] = mapped_column(String(32), nullable=False, default="monthly")
    rate_limit_spec: Mapped[str] = mapped_column(String(255), nullable=False, default="none")
    access_restriction_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str] = mapped_column(String(32), nullable=False, default="never_run")
    last_sync_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cursor_state_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class ExternalSyncRunORM(Base):
    """Immutable retrieval history row linking each external ingestion execution to provenance."""

    __tablename__ = "external_sync_runs"

    sync_run_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    source_key: Mapped[str] = mapped_column(
        String(120),
        ForeignKey("external_source_registry.source_key", ondelete="CASCADE"),
        index=True,
    )
    endpoint_or_file: Mapped[str] = mapped_column(Text, nullable=False)
    access_mechanism: Mapped[str] = mapped_column(String(64), nullable=False)
    query_params_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    records_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_upserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warnings_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class HsConcordanceORM(Base):
    """Curated strategic HS catalog and HS 2012/2017/2022 -> India ITC-HS crosswalk."""

    __tablename__ = "hs_concordance_catalog"

    hs_code_8: Mapped[str] = mapped_column(String(32), primary_key=True)
    hs6_code: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    sector_vertical: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    commodity_label: Mapped[str] = mapped_column(String(255), nullable=False)
    hs2022_code: Mapped[str] = mapped_column(String(32), nullable=False)
    hs2017_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hs2012_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    split_merge_flag: Mapped[str] = mapped_column(
        String(32), nullable=False, default="one_to_one"
    )
    concordance_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    application_label: Mapped[str] = mapped_column(String(255), nullable=False)
    buyer_sector_label: Mapped[str] = mapped_column(String(255), nullable=False)
    policy_levers_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    opportunity_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PolicyRegulationORM(Base):
    """Structured regulatory/policy notice (CPCB, MNRE, MHI, CBIC, BIS) gated for review."""

    __tablename__ = "policy_regulations"

    regulation_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    authority: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    instrument_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    notification_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    hs_codes_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    obligation_or_rate: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_id: Mapped[str] = mapped_column(
        String(120), ForeignKey("source_records.source_id", ondelete="RESTRICT"), index=True
    )
    access_mechanism: Mapped[str] = mapped_column(
        String(64), nullable=False, default="document_parse"
    )
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="needs_validation"
    )
    is_illustrative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
