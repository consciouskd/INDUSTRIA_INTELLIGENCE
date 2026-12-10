"""Canonical Pydantic v2 domain contracts aligned with Specification v1.1."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ClaimType = Literal[
    "official_statistic",
    "company_claim",
    "research_result",
    "estimate",
    "assumption",
    "forecast",
    "analyst_judgement",
]

FindingStatus = Literal[
    "new",
    "needs_validation",
    "validated",
    "rejected",
    "superseded",
]

ScaleTier = Literal["laboratory", "pilot", "demonstration", "commercial", "unknown"]

Cadence = Literal["daily", "weekly", "monthly", "annual", "ad_hoc"]

FreshnessState = Literal["fresh", "stale_data", "unknown"]

EntityType = Literal[
    "hs_code",
    "material",
    "product",
    "process_route",
    "facility_cluster",
    "company",
    "policy_instrument",
]

OpportunityDimensionKey = Literal[
    "market_demand_growth",
    "profitability_potential",
    "technology_advantage",
    "import_substitution_potential",
    "environmental_impact",
    "manufacturing_feasibility",
    "export_potential",
    "capital_efficiency",
    "government_support",
]

SectorVertical = Literal[
    "li_ion_battery",
    "solar_pv",
    "critical_minerals",
    "copper_alu_silver_ree",
    "ewaste_pcb",
]


class SourceRecordSchema(BaseModel):
    """Canonical source provenance record."""

    source_id: str
    canonical_url: str
    title: str
    publisher: str
    source_type: str
    cadence: Cadence = "monthly"
    publication_date: date | None = None
    retrieved_at: datetime
    content_hash: str | None = None
    license_notes: str | None = None
    quality_tier: Literal["primary_official", "peer_reviewed", "industry_filing", "secondary"] = (
        "primary_official"
    )
    limitations: str = ""
    freshness: FreshnessState = "fresh"
    access_mechanism: str = "curated_fixture"
    license_classification: str = "open_public"
    access_restriction_note: str | None = None
    last_sync_status: str = "ready"


class CanonicalEntitySchema(BaseModel):
    """Canonical domain entity with alias list for deduplication."""

    entity_id: str
    entity_type: EntityType
    canonical_name: str
    canonical_code: str | None = None
    aliases: list[str] = Field(default_factory=list)


class FindingConflictSchema(BaseModel):
    """Explicit side-by-side record of conflicting claims."""

    conflicting_finding_id: str
    summary: str
    source_title: str
    claim_value: str | None = None


class EvidenceFindingSchema(BaseModel):
    """Standard structured research finding emitted by agents or curated fixtures."""

    finding_id: str
    agent_id: str
    run_id: str
    title: str
    summary: str
    category: str
    geography: str = "India"
    entity_ids: list[str] = Field(default_factory=list)
    claim_type: ClaimType
    claim: str
    value: float | str | None = None
    unit: str | None = None
    period: str | None = None
    event_date: date | None = None
    source_id: str
    source_url: str
    source_title: str
    publisher: str
    publication_date: date | None = None
    retrieved_at: datetime
    evidence_excerpt_or_location: str
    source_quality: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    confidence_rationale: str
    limitations: str
    conflicts: list[FindingConflictSchema] = Field(default_factory=list)
    next_validation_step: str
    status: FindingStatus = "needs_validation"
    freshness: FreshnessState = "fresh"
    is_illustrative: bool = True


class FindingsSummaryCounts(BaseModel):
    """Aggregate workspace finding counts for Observatory & Canvas summaries."""

    total_all: int = 0
    validated: int = 0
    needs_validation: int = 0
    rejected: int = 0
    superseded: int = 0
    conflicts: int = 0
    stale: int = 0
    live: int = 0
    illustrative: int = 0
    agent_ids: list[str] = Field(default_factory=list)


class FindingsPageResponse(BaseModel):
    """Paginated evidence findings response with total counts and metadata."""

    items: list[EvidenceFindingSchema] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool
    summary_counts: FindingsSummaryCounts


class TradeObservationSchema(BaseModel):
    """HS-coded Indian import flow observation distinguishing China from total imports."""

    observation_id: str
    hs_code: str
    hs_revision: str
    commodity_name: str
    period: str
    frequency: Literal["annual", "monthly"] = "annual"
    flow_direction: Literal["import", "export"] = "import"
    origin_country: str
    partner_code: str | None = None
    is_china: bool
    import_value_usd: float | None = None
    import_value_inr_crore: float | None = None
    quantity: float | None = None
    quantity_unit: str | None = None
    normalized_qty_tonnes: float | None = None
    unit_value_usd_per_t: float | None = None
    fx_rate_used: float | None = None
    fx_source_id: str | None = None
    mirror_reported_usd: float | None = None
    mirror_gap_pct: float | None = None
    access_mechanism: str = "curated_fixture"
    transformation_log: list[str] = Field(default_factory=list)
    china_share_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    yoy_growth_pct: float | None = None
    policy_levers: list[str] = Field(default_factory=list)
    source_id: str
    publication_date: date | None = None
    retrieved_at: datetime
    is_illustrative: bool = True


class ProcessStageSchema(BaseModel):
    """Single stage in a material journey or recycling process route."""

    stage_order: int
    stage_name: str
    description: str
    scale_tier: ScaleTier | None = None
    recovery_yield_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    purity_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    energy_kwh_per_t: float | None = None
    water_m3_per_t: float | None = None
    chemicals_reagents: list[str] = Field(default_factory=list)
    residue_notes: str | None = None
    effluent_emissions_notes: str | None = None
    unknown_metrics: list[str] = Field(default_factory=list)


class ProcessRouteSchema(BaseModel):
    """Competing process route with strict TRL and mass-balance boundary separation."""

    route_id: str
    opportunity_id: str | None = None
    agent_id: str | None = None
    run_id: str | None = None
    route_category: Literal["recycling", "manufacturing"] = "recycling"
    material_name: str
    route_name: str
    trl_scale: ScaleTier
    trl_level: int | None = Field(default=None, ge=1, le=9)
    feedstock_basis: str
    recovery_definition: str
    stages: list[ProcessStageSchema] = Field(default_factory=list)
    entity_ids: list[str] = Field(default_factory=list)
    reagents: list[str] = Field(default_factory=list)
    machinery: list[str] = Field(default_factory=list)
    emissions_effluent_notes: str | None = None
    capex_basis: dict[str, Any] = Field(default_factory=dict)
    opex_basis: dict[str, Any] = Field(default_factory=dict)
    boundary_notes: str | None = None
    last_verified_at: datetime | None = None
    source_id: str
    source_title: str | None = None
    source_url: str | None = None
    publication_date: date | None = None
    freshness: FreshnessState = "fresh"
    is_illustrative: bool = True


MaterialRelationshipType = Literal[
    "imported_as",
    "generates_feedstock",
    "processed_by",
    "recovers_material",
    "supplies_manufacturing",
    "substitutes_import",
    "regulated_by",
    "targets_market",
]


class MaterialMarketLinkSchema(BaseModel):
    """Evidence-backed link connecting Agents 1, 2, and 3 across materials & markets."""

    link_id: str
    corridor_id: str
    from_entity_id: str
    to_entity_id: str
    relationship_type: MaterialRelationshipType
    stage_order: int = 1
    stage_label: str
    agent_id: str
    run_id: str
    route_id: str | None = None
    opportunity_id: str | None = None
    source_id: str
    finding_ids: list[str] = Field(default_factory=list)
    claim_type: ClaimType
    confidence_score: float = Field(ge=0.0, le=1.0)
    assumptions: list[str] = Field(default_factory=list)
    last_verified_at: datetime
    is_illustrative: bool = True


class DimensionScoreSchema(BaseModel):
    """Single scored dimension with evidence linkage and missing-data awareness."""

    dimension: OpportunityDimensionKey
    label: str
    weight: float = Field(gt=0.0, le=1.0)
    is_core: bool
    score: float | None = Field(default=None, ge=0.0, le=100.0)
    evidence_ids: list[str] = Field(default_factory=list)
    rationale: str
    has_evidence: bool


class OpportunityScoreSchema(BaseModel):
    """Versioned 9-dimension score separating attractiveness from confidence."""

    score_model_version: str
    calculated_at: datetime
    status: Literal["scored", "insufficient_evidence"]
    attractiveness_score: float | None = Field(default=None, ge=0.0, le=100.0)
    confidence_score: float = Field(ge=0.0, le=1.0)
    missing_core_dimensions: int
    missing_total_dimensions: int
    blocking_risk_flags: list[str] = Field(default_factory=list)
    dimensions: list[DimensionScoreSchema]


class FinancialLayerMetrics(BaseModel):
    """Financial inputs/outputs allowing explicit None ('unknown') for missing economics."""

    capex_inr_crore: float | None = None
    steady_state_ebitda_margin_pct: float | None = None
    gross_margin_pct: float | None = None
    payback_years: float | None = None
    irr_pct: float | None = None
    power_tariff_inr_per_kwh: float | None = None
    usd_inr_rate: float | None = None


class FinancialScenarioSchema(BaseModel):
    """Three-layer financial model enforcing zero fabricated economics."""

    scenario_id: str
    scenario_name: str
    currency_basis: str = "Constant FY26 INR"
    horizon_years: int = 10
    sourced_benchmarks: FinancialLayerMetrics
    user_inputs: FinancialLayerMetrics
    deterministic_outputs: FinancialLayerMetrics
    required_measurements: list[str] = Field(default_factory=list)
    is_illustrative: bool = True


class AuditEventSchema(BaseModel):
    """Immutable audit log entry for material changes and review actions."""

    event_id: str
    entity_type: str
    entity_id: str
    action: str
    actor: str
    detail: str
    created_at: datetime


class OpportunitySummarySchema(BaseModel):
    """Compact summary for Opportunity Explorer list and comparison."""

    opportunity_id: str
    title: str
    sector: str
    corridor: str
    summary: str
    primary_hs_codes: list[str]
    trl_scale: ScaleTier
    score_status: Literal["scored", "insufficient_evidence"]
    attractiveness_score: float | None
    confidence_score: float = Field(ge=0.0, le=1.0)
    blocking_risk_flags: list[str] = Field(default_factory=list)
    needs_human_review: bool
    is_illustrative: bool = True


class OpportunityDetailSchema(BaseModel):
    """Full evidence-backed opportunity view payload."""

    opportunity_id: str
    title: str
    sector: str
    corridor: str
    problem_statement: str
    summary: str
    primary_hs_codes: list[str]
    trl_scale: ScaleTier
    needs_human_review: bool
    unknowns: list[str] = Field(default_factory=list)
    validation_checklist: list[str] = Field(default_factory=list)
    score: OpportunityScoreSchema
    sources: list[SourceRecordSchema] = Field(default_factory=list)
    findings: list[EvidenceFindingSchema] = Field(default_factory=list)
    trade_observations: list[TradeObservationSchema] = Field(default_factory=list)
    process_routes: list[ProcessRouteSchema] = Field(default_factory=list)
    financial_scenarios: list[FinancialScenarioSchema] = Field(default_factory=list)
    audit_events: list[AuditEventSchema] = Field(default_factory=list)
    is_illustrative: bool = True


class ReviewQueueItemSchema(BaseModel):
    """Actionable review item surfaced in Command Centre and Agent Observatory."""

    item_id: str
    kind: Literal["conflict", "stale_source", "evidence_gate", "missing_economics"]
    title: str
    reason: str
    target_href: str
    severity: Literal["high", "medium", "info"]


class CommandCentreResponse(BaseModel):
    """Aggregated signal overview for the Phase 1 Industrial Command Centre."""

    is_illustrative: bool = True
    generated_at_utc: datetime
    total_opportunities: int
    scored_opportunities: int
    insufficient_evidence_opportunities: int
    findings_needing_review: int
    conflicting_claims_count: int
    stale_sources_count: int
    review_queue: list[ReviewQueueItemSchema] = Field(default_factory=list)
    top_import_signals: list[TradeObservationSchema] = Field(default_factory=list)
    opportunities: list[OpportunitySummarySchema] = Field(default_factory=list)


class CitationRefSchema(BaseModel):
    """Clickable evidence reference returned by Research Canvas."""

    finding_id: str
    title: str
    claim_type: ClaimType
    claim: str
    value: float | str | None = None
    unit: str | None = None
    source_id: str
    source_title: str
    publisher: str
    publication_date: date | None = None
    retrieved_at: datetime
    opportunity_id: str | None = None
    has_conflict: bool = False
    is_illustrative: bool = True


class ResearchAskRequest(BaseModel):
    """Natural-language question scoped to the platform evidence database."""

    question: str = Field(min_length=3, max_length=500)
    opportunity_id: str | None = None


class ResearchAskResponse(BaseModel):
    """Evidence-backed Research Canvas response with explicit insufficiency gates."""

    question: str
    evidence_status: Literal["grounded", "insufficient_evidence"]
    answer: str
    citations: list[CitationRefSchema] = Field(default_factory=list)
    conflicting_claims_detected: bool = False
    unknowns_noted: list[str] = Field(default_factory=list)
    provider_used: str
    is_illustrative: bool = True


class ResearchNoteCreate(BaseModel):
    """Payload to create a user research note linked to pinned evidence."""

    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=3, max_length=2000)
    pinned_finding_ids: list[str] = Field(default_factory=list)
    opportunity_id: str | None = None


class ResearchNoteSchema(BaseModel):
    """Saved research note attached to evidence records."""

    note_id: str
    owner_id: str = "default_workspace"
    title: str
    body: str
    pinned_finding_ids: list[str] = Field(default_factory=list)
    opportunity_id: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
    is_illustrative: bool = True


class PinCreateRequest(BaseModel):
    """Optional note when pinning an evidence finding."""

    note: str | None = Field(default=None, max_length=500)


class PinnedEvidenceSchema(BaseModel):
    """Persistent pinned evidence finding for side-by-side comparison."""

    pin_id: str
    owner_id: str = "default_workspace"
    finding_id: str
    note: str | None = None
    created_at: datetime
    finding: EvidenceFindingSchema | None = None


class CompareSelectionRequest(BaseModel):
    """Replace active side-by-side compare opportunity IDs (up to 3)."""

    opportunity_ids: list[str] = Field(default_factory=list, max_length=3)


class CompareSelectionResponse(BaseModel):
    """Persisted Opportunity Explorer compare selection."""

    owner_id: str = "default_workspace"
    opportunity_ids: list[str] = Field(default_factory=list)
    updated_at: datetime


class ResearchHistoryItemSchema(BaseModel):
    """Persisted Research Canvas Q&A history item."""

    query_id: str
    owner_id: str = "default_workspace"
    question: str
    opportunity_id: str | None = None
    evidence_status: Literal["grounded", "insufficient_evidence"]
    answer: str
    citations: list[CitationRefSchema] = Field(default_factory=list)
    conflicting_claims_detected: bool = False
    unknowns_noted: list[str] = Field(default_factory=list)
    provider_used: str
    is_illustrative: bool = True
    created_at: datetime


class PromoteCandidateRequest(BaseModel):
    """Promote a finding into a human-review-gated opportunity candidate."""

    finding_id: str
    title: str = Field(min_length=5, max_length=300)
    sector: str = Field(min_length=2, max_length=120)
    rationale: str = Field(min_length=5, max_length=1000)


class PromoteCandidateResponse(BaseModel):
    """Result of promoting a finding into a candidate opportunity."""

    candidate: OpportunitySummarySchema
    audit_event: AuditEventSchema


class SankeyNodeSchema(BaseModel):
    """Node in the 5-layer Import Flow Explorer Sankey diagram."""

    name: str
    layer: Literal["origin", "hs_chapter", "product", "application", "buyer_sector"]
    hs_code: str | None = None


class SankeyLinkSchema(BaseModel):
    """Directed flow edge linking adjacent Sankey layers with provenance IDs."""

    source: str
    target: str
    value: float = Field(gt=0.0, description="Import flow value in USD millions")
    china_share_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    hs_code: str
    hs_revision: str
    observation_ids: list[str] = Field(default_factory=list)
    source_id: str


class ImportFlowResponse(BaseModel):
    """Aggregated trade observations and ECharts Sankey structure with provenance."""

    period: str
    available_periods: list[str] = Field(default_factory=list)
    available_hs_codes: list[str] = Field(default_factory=list)
    total_india_imports_usd_million: float
    china_imports_usd_million: float
    filtered_flow_usd_million: float = 0.0
    china_dependency_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    is_illustrative: bool = True
    has_live_data: bool = False
    concordance_notes: list[str] = Field(default_factory=list)
    sankey_nodes: list[SankeyNodeSchema] = Field(default_factory=list)
    sankey_links: list[SankeyLinkSchema] = Field(default_factory=list)
    observations: list[TradeObservationSchema] = Field(default_factory=list)
    sources: list[SourceRecordSchema] = Field(default_factory=list)


class ImportIntelligenceRunRequest(BaseModel):
    """Parameters for triggering the Import Intelligence agent."""

    periods: list[str] | None = None
    hs_codes: list[str] | None = None
    sector_verticals: list[SectorVertical] | None = None
    use_live_comtrade: bool = False
    frequency: Literal["annual", "monthly"] = "annual"
    include_exports: bool = False
    include_top_partners: bool = False
    include_china_mirror: bool = False
    apply_fx_normalization: bool = False


class TradeCsvImportRequest(BaseModel):
    """Validated manual import payload for official Tradestat / DGCI&S CSV tables."""

    source_authority: Literal["tradestat", "dgcis"]
    file_name: str = Field(min_length=3, max_length=255)
    source_url: str = Field(min_length=8, max_length=1000)
    publication_date: date | None = None
    csv_content: str = Field(min_length=10)
    fx_rate_usd_inr: float | None = Field(default=None, gt=0.0)


class TradeCsvImportResponse(BaseModel):
    """Result of validating and persisting manual Tradestat/DGCI&S trade CSV."""

    sync_run_id: str
    source_id: str
    access_mechanism: str = "manual_import"
    observations_imported: int
    content_hash: str
    warnings: list[str] = Field(default_factory=list)
    imported_observations: list[TradeObservationSchema] = Field(default_factory=list)


class ResearchSyncRequest(BaseModel):
    """Parameters for incremental OpenAlex & optional patent ingestion."""

    query: str = Field(
        default="lithium iron phosphate battery black mass hydrometallurgical direct recycling",
        min_length=3,
        max_length=300,
    )
    entity_ids: list[str] = Field(default_factory=list)
    category: str = "recycling_literature"
    opportunity_id: str | None = None
    per_page: int = Field(default=5, ge=1, le=25)
    max_pages: int = Field(default=2, ge=1, le=5)
    from_updated_date: str | None = None
    include_epo_ops: bool = False
    epo_cql_query: str | None = None
    include_patentsview: bool = False


class ResearchSyncResponse(BaseModel):
    """Outcome of incremental research & patent ingestion run."""

    sync_run_id: str
    pages_fetched: int
    sources_ingested: int
    findings_ingested: int
    duplicates_skipped: int
    latest_updated_date: str | None = None
    warnings: list[str] = Field(default_factory=list)
    findings: list[EvidenceFindingSchema] = Field(default_factory=list)


class FilingImportRequest(BaseModel):
    """Manual or document-parsed BSE/NSE corporate disclosure or IPO patent entry."""

    filing_authority: Literal["bse_nse", "ipo_india", "company_disclosure", "kabil_disclosure"]
    entity_name: str = Field(min_length=2, max_length=200)
    reference_code: str = Field(min_length=2, max_length=120)
    title: str = Field(min_length=5, max_length=400)
    document_url: str = Field(min_length=8, max_length=1000)
    publication_date: date | None = None
    excerpt: str = Field(min_length=10, max_length=2000)
    numeric_value: float | str | None = None
    unit: str | None = None
    entity_ids: list[str] = Field(default_factory=list)
    opportunity_id: str | None = None
    access_mechanism: Literal["manual_import", "document_parse"] = "manual_import"


class FilingImportResponse(BaseModel):
    """Persisted manual filing & patent provenance outcome."""

    sync_run_id: str
    source: SourceRecordSchema
    finding: EvidenceFindingSchema
    content_hash: str


class AdvancedRecyclingRunRequest(BaseModel):
    """Execution parameters for Agent 2 (Advanced Recycling Intelligence)."""

    verticals: list[Literal["li_ion_lfp", "solar_pv", "ewaste_pcb"]] | None = None
    use_live_literature: bool = False


class RecyclingRouteComparisonResponse(BaseModel):
    """Side-by-side recycling process route comparison with strict boundary warnings."""

    corridor_id: str
    vertical: str
    routes: list[ProcessRouteSchema] = Field(default_factory=list)
    boundary_warnings: list[str] = Field(default_factory=list)
    entities: list[CanonicalEntitySchema] = Field(default_factory=list)
    material_links: list[MaterialMarketLinkSchema] = Field(default_factory=list)
    findings: list[EvidenceFindingSchema] = Field(default_factory=list)
    sources: list[SourceRecordSchema] = Field(default_factory=list)


class AgentRunRecordSchema(BaseModel):
    """Inspectable execution trail for runtime research agents."""

    run_id: str
    agent_id: str
    agent_name: str
    charter_summary: str
    status: Literal["completed", "failed"]
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    provider_used: str
    source_mode: Literal[
        "curated_snapshot",
        "un_comtrade_public_preview",
        "un_comtrade_live",
        "curated_recycling_corpus",
        "openalex_live",
        "curated_manufacturing_corpus",
        "usgs_mcs_live",
        "ibm_document_import",
    ]
    observations_ingested: int
    findings_emitted: int
    warnings: list[str] = Field(default_factory=list)
    audit_event_id: str
    is_illustrative: bool = True


class AgentRunsPageResponse(BaseModel):
    """Paginated runtime agent execution runs response."""

    items: list[AgentRunRecordSchema] = Field(default_factory=list)
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


class ManufacturingRunRequest(BaseModel):
    """Execution parameters for Agent 3 (Manufacturing Opportunity Intelligence)."""

    corridors: list[Literal["li_ion_cathode_battery", "solar_pv", "ewaste_pcb"]] | None = None
    refresh_upstream: bool = False


class ImportExposureSnapshotSchema(BaseModel):
    """Summary of Agent 1 HS import dependency linked into Agent 3 analysis."""

    hs_code: str
    commodity_name: str
    period: str
    total_import_usd_million: float
    china_import_usd_million: float
    china_share_pct: float | None = None
    source_id: str
    is_illustrative: bool = True


class CircularFeedstockInputSchema(BaseModel):
    """Actual Agent 2 recovered-material stream with explicit grade & qualification limits."""

    route_id: str
    route_name: str
    material_name: str
    trl_scale: ScaleTier
    trl_level: int | None = None
    recovery_yield_pct: float | None = None
    purity_pct: float | None = None
    meets_battery_grade_directly: bool = False
    purity_gap_notes: str
    supply_availability_notes: str
    source_id: str
    is_illustrative: bool = True


class ManufacturingCandidateBriefSchema(BaseModel):
    """Priority manufacturing opportunity connecting Agent 1 imports & Agent 2 outputs."""

    opportunity_id: str
    priority_rank: int = Field(ge=1, le=10)
    product_name: str
    hs_codes: list[str] = Field(default_factory=list)
    import_dependencies: list[ImportExposureSnapshotSchema] = Field(default_factory=list)
    circular_feedstock_inputs: list[CircularFeedstockInputSchema] = Field(default_factory=list)
    domestic_demand_signal: str
    indian_incumbents: list[str] = Field(default_factory=list)
    chinese_competitive_advantages: list[str] = Field(default_factory=list)
    machinery_and_process_barriers: list[str] = Field(default_factory=list)
    specification_and_qualification_gaps: list[str] = Field(default_factory=list)
    policy_levers: list[str] = Field(default_factory=list)
    export_potential_note: str
    capex_inr_crore: float | None = None
    opex_status: Literal["unknown", "sourced"] = "unknown"
    gross_margin_pct: float | None = None
    operating_margin_pct: float | None = None
    required_measurements: list[str] = Field(default_factory=list)
    score: OpportunityScoreSchema
    last_verified_at: datetime
    is_illustrative: bool = True


class ManufacturingEvaluationResponse(BaseModel):
    """Consolidated Agent 3 manufacturing landscape for battery & cathode substitution."""

    corridor_id: str
    candidates: list[ManufacturingCandidateBriefSchema] = Field(default_factory=list)
    routes: list[ProcessRouteSchema] = Field(default_factory=list)
    material_links: list[MaterialMarketLinkSchema] = Field(default_factory=list)
    findings: list[EvidenceFindingSchema] = Field(default_factory=list)
    sources: list[SourceRecordSchema] = Field(default_factory=list)


class SharedPipelineRunRequest(BaseModel):
    """Trigger coordinated Agent 1 -> Agent 2 -> Agent 3 -> Shared Engine pipeline."""

    use_live_comtrade: bool = False
    use_live_literature: bool = False
    periods: list[str] | None = None


class SharedPipelineRunResponse(BaseModel):
    """Execution summary across Import, Recycling, and Manufacturing intelligence."""

    pipeline_run_id: str
    corridor_id: str
    executed_at: datetime
    agent_runs: list[AgentRunRecordSchema] = Field(default_factory=list)
    import_observations_count: int
    recycling_routes_count: int
    manufacturing_candidates_count: int
    material_links_count: int
    has_live_trade_data: bool = False
    warnings: list[str] = Field(default_factory=list)


class MaterialToMarketNodeSchema(BaseModel):
    """Traceable node inside the unified Agent 1 -> Agent 2 -> Agent 3 graph."""

    entity_id: str
    label: str
    node_role: Literal[
        "import_flow",
        "domestic_demand",
        "recycling_feedstock",
        "recovery_route",
        "recovered_material",
        "manufacturing_product",
        "policy_lever",
        "end_market",
    ]
    agent_id: str
    hs_code: str | None = None
    trl_scale: ScaleTier | None = None
    source_ids: list[str] = Field(default_factory=list)
    finding_ids: list[str] = Field(default_factory=list)
    key_metrics: dict[str, Any] = Field(default_factory=dict)
    unknown_metrics: list[str] = Field(default_factory=list)
    last_verified_at: datetime | None = None
    is_illustrative: bool = True


class HydratedMaterialLinkSchema(MaterialMarketLinkSchema):
    """Material-to-Market edge enriched with readable labels & source provenance."""

    from_label: str
    to_label: str
    source_title: str
    source_url: str
    publication_date: date | None = None
    freshness: FreshnessState = "fresh"


class MaterialToMarketChainResponse(BaseModel):
    """Complete traceable Chinese imports -> recycling -> Indian manufacturing -> market graph."""

    corridor_id: str
    corridor_title: str
    generated_at: datetime
    has_live_trade_data: bool = False
    nodes: list[MaterialToMarketNodeSchema] = Field(default_factory=list)
    links: list[HydratedMaterialLinkSchema] = Field(default_factory=list)
    trade_observations: list[TradeObservationSchema] = Field(default_factory=list)
    recycling_routes: list[ProcessRouteSchema] = Field(default_factory=list)
    manufacturing_routes: list[ProcessRouteSchema] = Field(default_factory=list)
    manufacturing_candidates: list[ManufacturingCandidateBriefSchema] = Field(default_factory=list)
    findings: list[EvidenceFindingSchema] = Field(default_factory=list)
    sources: list[SourceRecordSchema] = Field(default_factory=list)
    boundary_warnings: list[str] = Field(default_factory=list)


class FindingReviewRequest(BaseModel):
    """Audited human review transition on an evidence finding."""

    status: Literal["validated", "needs_validation", "rejected", "superseded"]
    reviewer: str = Field(default="human_analyst", min_length=2, max_length=120)
    rationale: str = Field(min_length=5, max_length=1000)
    superseded_by_finding_id: str | None = None


class FindingReviewResponse(BaseModel):
    """Result of updating finding review status with immutable audit record."""

    finding: EvidenceFindingSchema
    audit_event: AuditEventSchema


class DuplicateRecordItemSchema(BaseModel):
    """Member item in a candidate duplicate cluster."""

    record_type: Literal["finding", "opportunity"]
    record_id: str
    title: str
    agent_or_sector: str
    source_id: str | None = None
    status: str
    is_illustrative: bool = True


class DuplicateClusterSchema(BaseModel):
    """Transparent duplicate candidate group; never silently mutates sources."""

    cluster_id: str
    record_type: Literal["finding", "opportunity"]
    similarity_score: float = Field(ge=0.0, le=1.0)
    match_reasons: list[str] = Field(default_factory=list)
    recommended_action: Literal[
        "review_and_supersede_if_redundant",
        "preserve_side_by_side_conflict",
        "link_as_related_corridor",
    ]
    items: list[DuplicateRecordItemSchema] = Field(default_factory=list)


class DeduplicationReportSchema(BaseModel):
    """Non-destructive workspace deduplication scan across findings & opportunities."""

    generated_at: datetime
    finding_clusters: list[DuplicateClusterSchema] = Field(default_factory=list)
    opportunity_clusters: list[DuplicateClusterSchema] = Field(default_factory=list)
    canonical_aliases_checked: int
    auto_merged_count: int = 0


class OpportunityApprovalRequest(BaseModel):
    """Human approval workflow decision on an opportunity."""

    action: Literal[
        "approve_for_feasibility",
        "request_more_evidence",
        "reject_candidate",
        "clear_review_gate",
    ]
    reviewer: str = Field(default="human_analyst", min_length=2, max_length=120)
    rationale: str = Field(min_length=5, max_length=1000)
    override_gate: bool = False
    override_justification: str | None = Field(default=None, max_length=1000)


class OpportunityApprovalResponse(BaseModel):
    """Outcome of opportunity review with explicit gate & override metadata."""

    opportunity: OpportunitySummarySchema
    gate_overridden: bool = False
    active_blockers: list[str] = Field(default_factory=list)
    audit_event: AuditEventSchema


class ScoreScenarioRequest(BaseModel):
    """Custom 9-dimension weight override simulation (read-only vs. baseline)."""

    scenario_name: str = Field(default="Custom Weight Scenario", min_length=2, max_length=120)
    weight_overrides: dict[OpportunityDimensionKey, float]


class ScoreScenarioResponse(BaseModel):
    """Side-by-side comparison of baseline vs. simulated scenario scores."""

    opportunity_id: str
    scenario_name: str
    baseline_score: OpportunityScoreSchema
    simulated_score: OpportunityScoreSchema
    delta_attractiveness: float | None = None
    baseline_mutated: bool = False


ClusterPresetId = Literal["custom", "gidc_gujarat", "midc_maharashtra", "sipcot_tamil_nadu"]
PowerSourceType = Literal["grid_industrial", "re_open_access"]


class FeasibilityAssumptionsInput(BaseModel):
    """User-defined Feasibility Lab assumptions; missing core economics stay None."""

    currency_basis: str = Field(default="Constant FY26 INR", max_length=64)
    horizon_years: int = Field(default=10, ge=3, le=20)
    usd_inr_rate: float | None = Field(default=None, gt=0.0)

    annual_feedstock_capacity_tpa: float | None = Field(default=None, gt=0.0)
    year1_utilization_pct: float = Field(default=60.0, gt=0.0, le=100.0)
    year2_utilization_pct: float = Field(default=80.0, gt=0.0, le=100.0)
    year3_plus_utilization_pct: float = Field(default=90.0, gt=0.0, le=100.0)

    recovery_yield_pct: float | None = Field(default=None, gt=0.0, le=100.0)
    product_purity_pct: float | None = Field(default=None, gt=0.0, le=100.0)
    selling_price_inr_per_tonne: float | None = Field(default=None, gt=0.0)
    selling_price_usd_per_tonne: float | None = Field(default=None, gt=0.0)

    capex_inr_crore: float | None = Field(default=None, gt=0.0)
    cluster_preset: ClusterPresetId = "custom"
    land_lease_inr_lakh_per_year: float | None = Field(default=None, ge=0.0)
    feedstock_cost_inr_per_tonne: float | None = Field(default=None, ge=0.0)
    reagent_cost_inr_per_tonne: float | None = Field(default=None, ge=0.0)
    power_source: PowerSourceType = "grid_industrial"
    power_kwh_per_tonne: float | None = Field(default=None, ge=0.0)
    power_tariff_inr_per_kwh: float | None = Field(default=None, ge=0.0)
    logistics_inr_per_tonne: float | None = Field(default=None, ge=0.0)
    fixed_om_inr_crore_per_year: float | None = Field(default=None, ge=0.0)

    corporate_tax_rate_pct: float = Field(default=25.17, ge=0.0, le=50.0)
    depreciation_years: int = Field(default=10, ge=3, le=20)
    receivable_days: float = Field(default=45.0, ge=0.0, le=180.0)
    inventory_days: float = Field(default=30.0, ge=0.0, le=180.0)
    payable_days: float = Field(default=30.0, ge=0.0, le=180.0)
    gst_itc_lag_days: float = Field(default=45.0, ge=0.0, le=180.0)
    gst_rate_pct: float = Field(default=18.0, ge=0.0, le=28.0)
    wacc_pct: float = Field(default=12.0, gt=0.0, le=35.0)


class YearlyCashFlowRow(BaseModel):
    """Single annual row of the 10-year constant-INR FCFF project schedule."""

    year: int
    utilization_pct: float
    feedstock_tonnes: float
    recovered_output_tonnes: float
    revenue_inr_crore: float
    variable_opex_inr_crore: float
    fixed_opex_inr_crore: float
    ebitda_inr_crore: float
    depreciation_inr_crore: float
    ebit_inr_crore: float
    tax_inr_crore: float
    working_capital_level_inr_crore: float
    delta_working_capital_inr_crore: float
    capex_outflow_inr_crore: float
    free_cash_flow_inr_crore: float
    cumulative_fcf_inr_crore: float
    discounted_fcf_inr_crore: float
    cumulative_discounted_fcf_inr_crore: float


class UnitEconomicsSteadyStateSchema(BaseModel):
    """Year-3+ steady-state INR unit economics."""

    steady_state_year: int
    annual_feedstock_tonnes: float
    annual_recovered_tonnes: float
    effective_selling_price_inr_per_tonne: float
    revenue_inr_crore: float
    feedstock_opex_inr_crore: float
    reagent_opex_inr_crore: float
    power_opex_inr_crore: float
    logistics_opex_inr_crore: float
    fixed_om_and_lease_inr_crore: float
    total_opex_inr_crore: float
    cost_per_recovered_tonne_inr: float
    ebitda_inr_crore: float
    gross_margin_pct: float
    ebitda_margin_pct: float
    gst_working_capital_tieup_inr_crore: float


class BreakEvenResultSchema(BaseModel):
    """Analytical steady-state contribution and EBITDA break-even metrics."""

    status: Literal["achievable", "unachievable_negative_contribution", "insufficient_data"]
    contribution_margin_inr_per_feedstock_tonne: float | None = None
    break_even_annual_feedstock_tonnes: float | None = None
    break_even_annual_output_tonnes: float | None = None
    break_even_utilization_pct: float | None = None
    note: str


class TornadoBarSchema(BaseModel):
    """One-at-a-time sensitivity bar sorted by NPV swing."""

    parameter_key: str
    parameter_label: str
    base_value_display: str
    swing_pct: float
    low_input_npv_inr_crore: float
    high_input_npv_inr_crore: float
    low_case_irr_pct: float | None = None
    high_case_irr_pct: float | None = None
    npv_spread_inr_crore: float


class IrrComputationSchema(BaseModel):
    """Explicit post-tax IRR result diagnosing missing or multiple sign-change roots."""

    irr_pct: float | None = None
    status: Literal[
        "unique_solution",
        "multiple_sign_changes_ambiguous",
        "no_real_root",
        "insufficient_data",
    ]
    sign_changes_count: int = 0
    note: str


class FeasibilityComputeRequest(BaseModel):
    """Request to compute (and optionally save) an INR Feasibility Lab scenario."""

    opportunity_id: str
    scenario_name: str = Field(default="Analyst Working Case", min_length=2, max_length=255)
    save_scenario: bool = False
    assumptions: FeasibilityAssumptionsInput


class FeasibilityScenarioDetailSchema(BaseModel):
    """Computed or persisted Phase 4 Feasibility Lab scenario payload."""

    scenario_id: str | None = None
    opportunity_id: str
    scenario_name: str
    evaluation_status: Literal["evaluated", "insufficient_data"]
    currency_basis: str
    horizon_years: int
    sourced_benchmarks: FinancialLayerMetrics
    assumptions: FeasibilityAssumptionsInput
    deterministic_outputs: FinancialLayerMetrics
    irr_detail: IrrComputationSchema
    npv_inr_crore: float | None = None
    payback_years: float | None = None
    discounted_payback_years: float | None = None
    steady_state_unit_economics: UnitEconomicsSteadyStateSchema | None = None
    break_even: BreakEvenResultSchema
    cashflow_schedule: list[YearlyCashFlowRow] = Field(default_factory=list)
    tornado_sensitivity: list[TornadoBarSchema] = Field(default_factory=list)
    required_measurements: list[str] = Field(default_factory=list)
    disclosure_notes: list[str] = Field(default_factory=list)
    saved: bool = False
    is_illustrative: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ClusterBenchmarkPresetSchema(BaseModel):
    """Explicitly labeled Indian industrial cluster assumption preset (never a project quote)."""

    preset_id: ClusterPresetId
    label: str
    state: str
    grid_tariff_inr_per_kwh: float
    re_open_access_tariff_inr_per_kwh: float
    typical_land_lease_inr_lakh_per_year: float
    disclosure_note: str


class SourcedContextNoteSchema(BaseModel):
    """Traceable sourced signal surfaced to Feasibility Lab from Agents 1, 2, or 3."""

    source_domain: Literal["trade", "recycling_route", "manufacturing_route", "finding"]
    reference_id: str
    title: str
    metric_summary: str
    source_id: str | None = None
    is_illustrative: bool = True


class FeasibilityContextResponse(BaseModel):
    """Hydrated context for Feasibility Lab separating sourced evidence from user scenarios."""

    opportunity: OpportunitySummarySchema
    sourced_benchmarks: FinancialLayerMetrics
    sourced_signals: list[SourcedContextNoteSchema] = Field(default_factory=list)
    required_measurements: list[str] = Field(default_factory=list)
    cluster_presets: list[ClusterBenchmarkPresetSchema] = Field(default_factory=list)
    saved_scenarios: list[FeasibilityScenarioDetailSchema] = Field(default_factory=list)


class ExternalSourceRegistrySchema(BaseModel):
    """External data source governance record with licensing and sync state."""

    source_key: str
    display_name: str
    domain: str
    authority: str
    base_url: str
    access_mechanism: str
    license_classification: str
    auth_env_var: str | None = None
    cadence: Cadence = "monthly"
    rate_limit_spec: str
    access_restriction_note: str
    is_enabled: bool = True
    auth_configured: bool = False
    last_sync_at: datetime | None = None
    last_sync_status: str = "never_run"
    last_sync_summary: str = ""
    freshness: FreshnessState = "unknown"
    cursor_state: dict[str, str] = Field(default_factory=dict)


class ExternalSyncRunSchema(BaseModel):
    """Auditable retrieval history row for external source ingestion."""

    sync_run_id: str
    source_key: str
    endpoint_or_file: str
    access_mechanism: str
    query_params: dict[str, str] = Field(default_factory=dict)
    content_hash: str
    records_fetched: int
    records_upserted: int
    warnings: list[str] = Field(default_factory=list)
    status: str
    error_message: str | None = None
    started_at: datetime
    finished_at: datetime


class HsConcordanceItemSchema(BaseModel):
    """Strategic HS corridor with multi-revision concordance metadata."""

    hs_code_8: str
    hs6_code: str
    sector_vertical: SectorVertical
    commodity_label: str
    hs2022_code: str
    hs2017_code: str | None = None
    hs2012_code: str | None = None
    split_merge_flag: Literal["one_to_one", "split_from_prior", "new_in_hs2022"] = "one_to_one"
    concordance_note: str
    application_label: str
    buyer_sector_label: str
    policy_levers: list[str] = Field(default_factory=list)
    opportunity_id: str | None = None
    is_active: bool = True


class HsConcordanceResolutionSchema(BaseModel):
    """Lookup response normalizing historical/6-digit HS codes to HS 2022 targets."""

    query_code: str
    matched: bool
    exact_match: HsConcordanceItemSchema | None = None
    related_hs2022_targets: list[HsConcordanceItemSchema] = Field(default_factory=list)
    resolution_note: str


class TradeCorridorAnalyticsItemSchema(BaseModel):
    """Deterministic trade analytics per strategic HS code (no fabricated estimates)."""

    hs_code: str
    commodity_name: str
    sector_vertical: str
    period_range: str
    latest_period: str
    total_import_usd: float
    total_export_usd: float | None = None
    trade_balance_usd: float | None = None
    china_import_usd: float
    rest_of_world_import_usd: float
    china_share_pct: float | None = None
    normalized_import_tonnes: float | None = None
    unit_value_usd_per_t: float | None = None
    hhi_score: float | None = None
    hhi_basis: Literal[
        "full_partner_disaggregation",
        "lower_bound_china_vs_row",
        "insufficient_data",
    ] = "insufficient_data"
    cagr_pct: float | None = None
    cagr_periods_used: str | None = None
    cagr_note: str
    rca_index: float | None = None
    rca_note: str
    mirror_reported_usd: float | None = None
    mirror_gap_pct: float | None = None
    concordance_flag: str = "one_to_one"
    has_live_data: bool = False


class TradeAnalyticsResponse(BaseModel):
    """Aggregated deterministic trade analytics across strategic HS corridors."""

    generated_at: datetime
    corridor_count: int
    items: list[TradeCorridorAnalyticsItemSchema] = Field(default_factory=list)
    methodology_notes: list[str] = Field(default_factory=list)


class PolicyRegulationSchema(BaseModel):
    """Structured regulatory/compliance policy notice with explicit access mode."""

    regulation_id: str
    authority: Literal["CPCB", "MNRE", "MHI", "CBIC", "BIS", "MINISTRY_OF_MINES"]
    instrument_type: Literal[
        "epr", "almm", "pli", "customs_tariff", "qco", "ncmm", "mineral_auction"
    ]
    title: str
    notification_ref: str
    effective_date: date | None = None
    hs_codes: list[str] = Field(default_factory=list)
    summary: str
    obligation_or_rate: str
    source_id: str
    access_mechanism: str
    review_status: Literal["needs_validation", "validated", "rejected"] = "needs_validation"
    is_illustrative: bool = False


class PolicyParseRequest(BaseModel):
    """Official policy notification text/CSV/HTML excerpt for deterministic parsing."""

    authority: Literal["CPCB", "MNRE", "MHI", "CBIC", "BIS", "MINISTRY_OF_MINES"]
    instrument_type: Literal[
        "epr", "almm", "pli", "customs_tariff", "qco", "ncmm", "mineral_auction"
    ]
    title: str = Field(min_length=5, max_length=400)
    notification_ref: str = Field(min_length=2, max_length=120)
    source_url: str = Field(min_length=8, max_length=1000)
    effective_date: date | None = None
    document_text: str = Field(min_length=15, max_length=12000)
    explicit_hs_codes: list[str] = Field(default_factory=list)
    explicit_obligation_or_rate: str | None = None
    access_mechanism: Literal["document_parse", "manual_import"] = "document_parse"


class PolicyParseResponse(BaseModel):
    """Parsed policy regulation paired with provenance, extracted codes & sync telemetry."""

    sync_run_id: str
    regulation: PolicyRegulationSchema
    source: SourceRecordSchema
    extracted_hs_codes: list[str] = Field(default_factory=list)
    extracted_standards: list[str] = Field(default_factory=list)
    extracted_rates: list[str] = Field(default_factory=list)
    content_hash: str


class PolicyReviewRequest(BaseModel):
    """Human review decision on an ingested policy regulation."""

    review_status: Literal["validated", "needs_validation", "rejected"]
    reviewer: str = Field(default="human_analyst", min_length=2, max_length=120)
    rationale: str = Field(min_length=5, max_length=1000)


class UsgsSyncRequest(BaseModel):
    """Request to sync USGS Mineral Commodity Summaries World Data CSV."""

    item_id: str = Field(default="6798fd34d34ea8c18376e8ee", min_length=8, max_length=64)
    strategic_only: bool = True
    csv_text: str | None = Field(default=None, max_length=500000)


class UsgsSyncResponse(BaseModel):
    """Telemetry from idempotent USGS MCS ingestion."""

    sync_run_id: str
    agent_run_id: str
    source_url: str
    content_hash: str
    rows_parsed: int
    findings_upserted: int
    withheld_count: int
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class MineralSupplyMatrixItemSchema(BaseModel):
    """Per-mineral & production-type summary separating actual, est, reserves & capacity."""

    mineral_slug: str
    commodity_name: str
    series_type: str
    world_production_2023_t: float | None = None
    world_production_2024_est_t: float | None = None
    world_reserves_2024_t: float | None = None
    world_capacity_2023_t: float | None = None
    world_capacity_2024_est_t: float | None = None
    top_producer_country: str | None = None
    top_producer_share_pct: float | None = None
    india_production_2023_t: float | None = None
    india_production_2024_est_t: float | None = None
    india_reserves_2024_t: float | None = None
    withheld_or_na_count: int = 0
    total_findings_count: int = 0
    needs_validation_count: int = 0
    linked_hs_codes: list[str] = Field(default_factory=list)
    india_cy2024_import_usd_m: float | None = None
    is_illustrative: bool = False


class MineralSupplyMatrixResponse(BaseModel):
    """Aggregated Agent 6 Critical Minerals supply matrix response."""

    generated_at: datetime
    mineral_count: int
    total_findings: int
    items: list[MineralSupplyMatrixItemSchema] = Field(default_factory=list)
    methodology_notes: list[str] = Field(default_factory=list)


class IbmMineralRowInput(BaseModel):
    """Structured IBM IMYB or NMI mineral observation row."""

    mineral: str = Field(min_length=1, max_length=120)
    stage: Literal[
        "occurrence",
        "exploration_resource",
        "classified_resource",
        "recoverable_reserve",
        "mine_production",
        "installed_capacity",
        "announced_capacity",
        "commercial_output",
    ]
    geography: str = Field(default="India", max_length=120)
    reporting_period: str = Field(min_length=2, max_length=64)
    value: str | float | int | None = None
    unit: str | None = Field(default=None, max_length=64)
    material_basis: Literal[
        "ore_tonnes",
        "contained_metal_tonnes",
        "concentrate_tonnes",
        "unspecified",
    ] = "unspecified"
    unfc_code: str | None = Field(default=None, max_length=16)
    unfc_e: str | None = Field(default=None, max_length=8)
    unfc_f: str | None = Field(default=None, max_length=8)
    unfc_g: str | None = Field(default=None, max_length=8)
    page_number: int | None = Field(default=None, ge=1)
    table_identifier: str | None = Field(default=None, max_length=160)


class IbmIngestRequest(BaseModel):
    """Controlled IBM IMYB / NMI ingestion request (CSV, XLSX base64, PDF base64, or rows)."""

    source_key: Literal["src-reg-ibm-myb", "src-reg-ibm-nmi"] = "src-reg-ibm-myb"
    document_title: str = Field(min_length=3, max_length=280)
    source_url: str = Field(
        default="https://ibm.gov.in/IBMPortal/pages/Indian_Minerals_Yearbook",
        min_length=8,
        max_length=500,
    )
    publication_year: int | None = Field(default=2024, ge=1990, le=2035)
    publication_date: str | None = Field(default=None, max_length=32)
    csv_text: str | None = Field(default=None, max_length=500000)
    xlsx_base64: str | None = Field(default=None, max_length=2000000)
    pdf_base64: str | None = Field(default=None, max_length=4000000)
    rows: list[IbmMineralRowInput] = Field(default_factory=list)


class IbmIngestResponse(BaseModel):
    """Telemetry from controlled idempotent IBM IMYB/NMI ingestion."""

    sync_run_id: str
    agent_run_id: str
    source_key: str
    source_id: str
    extraction_method: str
    extraction_status: Literal["completed", "partial", "manual_review_required", "failed"]
    content_hash: str
    document_changed: bool = False
    rows_extracted: int
    rows_rejected: int
    findings_upserted: int
    manual_review_count: int
    warnings: list[str] = Field(default_factory=list)
    rejected_reasons: list[str] = Field(default_factory=list)
    is_illustrative: bool = False


class IbmSourceStatusItem(BaseModel):
    """Operational status for an IBM registered source (IMYB or NMI)."""

    source_key: str
    display_name: str
    source_status: Literal["IMPORT_BASED", "LIVE_VERIFIED", "FAILED", "ADAPTER_ONLY"]
    last_sync_at: datetime | None = None
    last_sync_status: str
    reporting_periods: list[str] = Field(default_factory=list)
    imported_records_count: int = 0
    needs_validation_count: int = 0
    validated_count: int = 0
    extraction_warnings: list[str] = Field(default_factory=list)


class IbmFindingSummaryItem(BaseModel):
    """Traceable IBM Indian mineral finding surfaced separately from USGS CY data."""

    finding_id: str
    source_key: str
    mineral_slug: str
    mineral_label: str
    stage_category: str
    claim_type: str
    geography: str
    period: str
    value_text: str | None = None
    unit: str | None = None
    status: str
    evidence_excerpt_or_location: str
    limitations: str
    is_illustrative: bool = False


class AuctionBlockImportRequest(BaseModel):
    """Critical mineral auction block status (Composite Licence CL vs Mining Lease ML)."""

    mineral: str = Field(min_length=2, max_length=120)
    block_name: str = Field(min_length=2, max_length=240)
    state: str = Field(min_length=2, max_length=120)
    tranche: str = Field(min_length=1, max_length=64)
    licence_type: Literal["CL", "ML"]
    exploration_stage: Literal["G1", "G2", "G3", "G4"]
    auction_status: Literal["notified", "preferred_bidder_selected", "annulled", "awarded"]
    preferred_bidder: str | None = Field(default=None, max_length=200)
    source_url: str = Field(default="https://mines.gov.in/", min_length=8, max_length=500)
    publication_date: date | None = None


class AuctionBlockImportResponse(BaseModel):
    """Persisted critical mineral auction block finding & governance status."""

    sync_run_id: str
    source_id: str
    finding_id: str
    mineral_slug: str
    licence_type: Literal["CL", "ML"]
    exploration_stage: Literal["G1", "G2", "G3", "G4"]
    stage_category: str
    status: Literal["needs_validation"] = "needs_validation"
    content_hash: str
    warnings: list[str] = Field(default_factory=list)
    is_illustrative: bool = False


class GsiNgdrMertImportRequest(BaseModel):
    """Manual import of user-downloaded GSI/NGDR MERT exploration summary (no auth bypass)."""

    mineral: str = Field(min_length=2, max_length=120)
    block_or_deposit_name: str = Field(min_length=2, max_length=240)
    state: str = Field(min_length=2, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    exploration_stage: Literal["G1", "G2", "G3", "G4"]
    unfc_code: str | None = Field(default=None, max_length=16)
    report_reference: str = Field(min_length=2, max_length=160)
    publication_date: date | None = None
    source_url: str = Field(default="https://ngdr.gsi.gov.in/", min_length=8, max_length=500)
    tonnage_value: float | str | None = None
    tonnage_unit: str | None = Field(default=None, max_length=64)
    material_basis: Literal[
        "ore_tonnes",
        "contained_metal_tonnes",
        "concentrate_tonnes",
        "unspecified",
    ] = "ore_tonnes"
    assay_grade_text: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class GsiNgdrMertImportResponse(BaseModel):
    """Persisted GSI/NGDR MERT exploration finding (always resource, never reserve)."""

    sync_run_id: str
    source_id: str
    finding_id: str
    cluster_entity_id: str | None = None
    mineral_slug: str
    exploration_stage: Literal["G1", "G2", "G3", "G4"]
    stage_category: str = "indian_mineral_resource"
    normalized_tonnes: float | None = None
    normalized_unit: str | None = None
    status: Literal["needs_validation"] = "needs_validation"
    content_hash: str
    warnings: list[str] = Field(default_factory=list)
    is_illustrative: bool = False


class IndiaVsUsgsDossierItem(BaseModel):
    """Side-by-side India Domestic (IBM/NCMM/NGDR) vs. Global USGS CY supply summary."""

    mineral_slug: str
    mineral_label: str
    usgs_series_count: int = 0
    usgs_india_prod_2023_t: float | None = None
    usgs_india_reserves_2024_t: float | None = None
    indian_reserve_findings_count: int = 0
    indian_resource_findings_count: int = 0
    indian_production_findings_count: int = 0
    auction_and_kabil_count: int = 0
    basis_note: str


class IbmMineralsStatusResponse(BaseModel):
    """Consolidated Agent 6.2 Indian mineral, NCMM, auction, KABIL & NGDR status."""

    generated_at: datetime
    sources: list[IbmSourceStatusItem] = Field(default_factory=list)
    total_ibm_findings: int = 0
    needs_validation_count: int = 0
    validated_count: int = 0
    findings: list[IbmFindingSummaryItem] = Field(default_factory=list)
    ncmm_policies_count: int = 0
    auction_blocks_count: int = 0
    kabil_disclosures_count: int = 0
    gsi_ngdr_reports_count: int = 0
    india_vs_usgs_dossier: list[IndiaVsUsgsDossierItem] = Field(default_factory=list)
    methodology_notes: list[str] = Field(default_factory=list)
