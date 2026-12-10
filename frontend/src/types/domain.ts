export type ClaimType =
  | "official_statistic"
  | "company_claim"
  | "research_result"
  | "estimate"
  | "assumption"
  | "forecast"
  | "analyst_judgement";

export type FindingStatus =
  | "new"
  | "needs_validation"
  | "validated"
  | "rejected"
  | "superseded";

export type ScaleTier =
  | "laboratory"
  | "pilot"
  | "demonstration"
  | "commercial"
  | "unknown";

export type Cadence = "daily" | "weekly" | "monthly" | "annual" | "ad_hoc";

export type FreshnessState = "fresh" | "stale_data" | "unknown";

export type OpportunityDimensionKey =
  | "market_demand_growth"
  | "profitability_potential"
  | "technology_advantage"
  | "import_substitution_potential"
  | "environmental_impact"
  | "manufacturing_feasibility"
  | "export_potential"
  | "capital_efficiency"
  | "government_support";

export interface SourceRecord {
  source_id: string;
  canonical_url: string;
  title: string;
  publisher: string;
  source_type: string;
  cadence: Cadence;
  publication_date: string | null;
  retrieved_at: string;
  content_hash: string | null;
  license_notes: string | null;
  quality_tier: "primary_official" | "peer_reviewed" | "industry_filing" | "secondary";
  limitations: string;
  freshness: FreshnessState;
}

export interface FindingConflict {
  conflicting_finding_id: string;
  summary: string;
  source_title: string;
  claim_value: string | null;
}

export interface EvidenceFinding {
  finding_id: string;
  agent_id: string;
  run_id: string;
  title: string;
  summary: string;
  category: string;
  geography: string;
  entity_ids: string[];
  claim_type: ClaimType;
  claim: string;
  value: number | string | null;
  unit: string | null;
  period: string | null;
  event_date: string | null;
  source_id: string;
  source_url: string;
  source_title: string;
  publisher: string;
  publication_date: string | null;
  retrieved_at: string;
  evidence_excerpt_or_location: string;
  source_quality: string;
  confidence_score: number;
  confidence_rationale: string;
  limitations: string;
  conflicts: FindingConflict[];
  next_validation_step: string;
  status: FindingStatus;
  freshness: FreshnessState;
  is_illustrative: boolean;
}

export interface FindingsSummaryCounts {
  total_all: number;
  validated: number;
  needs_validation: number;
  rejected: number;
  superseded: number;
  conflicts: number;
  stale: number;
  live: number;
  illustrative: number;
  agent_ids: string[];
}

export interface FindingsPageResponse {
  items: EvidenceFinding[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
  summary_counts: FindingsSummaryCounts;
}

export interface AgentRunsPageResponse {
  items: AgentRunRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface TradeObservation {
  observation_id: string;
  hs_code: string;
  hs_revision: string;
  commodity_name: string;
  period: string;
  origin_country: string;
  is_china: boolean;
  import_value_usd: number | null;
  import_value_inr_crore: number | null;
  quantity: number | null;
  quantity_unit: string | null;
  china_share_pct: number | null;
  yoy_growth_pct: number | null;
  policy_levers: string[];
  source_id: string;
  publication_date: string | null;
  retrieved_at: string;
  is_illustrative: boolean;
}

export interface ProcessStage {
  stage_order: number;
  stage_name: string;
  description: string;
  scale_tier?: ScaleTier | null;
  recovery_yield_pct: number | null;
  purity_pct: number | null;
  energy_kwh_per_t: number | null;
  water_m3_per_t: number | null;
  chemicals_reagents?: string[];
  residue_notes: string | null;
  effluent_emissions_notes?: string | null;
  unknown_metrics: string[];
}

export interface ProcessRoute {
  route_id: string;
  opportunity_id?: string | null;
  agent_id?: string | null;
  run_id?: string | null;
  route_category?: "recycling" | "manufacturing";
  material_name: string;
  route_name: string;
  trl_scale: ScaleTier;
  trl_level: number | null;
  feedstock_basis: string;
  recovery_definition: string;
  stages: ProcessStage[];
  entity_ids?: string[];
  reagents?: string[];
  machinery?: string[];
  emissions_effluent_notes?: string | null;
  capex_basis?: Record<string, unknown>;
  opex_basis?: Record<string, unknown>;
  boundary_notes?: string | null;
  last_verified_at?: string | null;
  source_id: string;
  source_title?: string | null;
  source_url?: string | null;
  publication_date?: string | null;
  freshness?: FreshnessState;
  is_illustrative: boolean;
}

export type MaterialRelationshipType =
  | "imported_as"
  | "generates_feedstock"
  | "processed_by"
  | "recovers_material"
  | "supplies_manufacturing"
  | "substitutes_import"
  | "regulated_by"
  | "targets_market";

export interface MaterialMarketLink {
  link_id: string;
  corridor_id: string;
  from_entity_id: string;
  to_entity_id: string;
  relationship_type: MaterialRelationshipType;
  stage_order: number;
  stage_label: string;
  agent_id: string;
  run_id: string;
  route_id: string | null;
  opportunity_id: string | null;
  source_id: string;
  finding_ids: string[];
  claim_type: ClaimType;
  confidence_score: number;
  assumptions: string[];
  last_verified_at: string;
  is_illustrative: boolean;
}

export interface CanonicalEntity {
  entity_id: string;
  entity_type:
    | "hs_code"
    | "material"
    | "product"
    | "process_route"
    | "facility_cluster"
    | "company"
    | "policy_instrument";
  canonical_name: string;
  canonical_code: string | null;
  aliases: string[];
}

export interface RecyclingRouteComparisonResponse {
  corridor_id: string;
  vertical: string;
  routes: ProcessRoute[];
  boundary_warnings: string[];
  entities: CanonicalEntity[];
  material_links: MaterialMarketLink[];
  findings: EvidenceFinding[];
  sources: SourceRecord[];
}

export interface DimensionScore {
  dimension: OpportunityDimensionKey;
  label: string;
  weight: number;
  is_core: boolean;
  score: number | null;
  evidence_ids: string[];
  rationale: string;
  has_evidence: boolean;
}

export interface OpportunityScore {
  score_model_version: string;
  calculated_at: string;
  status: "scored" | "insufficient_evidence";
  attractiveness_score: number | null;
  confidence_score: number;
  missing_core_dimensions: number;
  missing_total_dimensions: number;
  blocking_risk_flags: string[];
  dimensions: DimensionScore[];
}

export interface FinancialLayerMetrics {
  capex_inr_crore: number | null;
  steady_state_ebitda_margin_pct: number | null;
  gross_margin_pct: number | null;
  payback_years: number | null;
  irr_pct: number | null;
  power_tariff_inr_per_kwh: number | null;
  usd_inr_rate: number | null;
}

export interface FinancialScenario {
  scenario_id: string;
  scenario_name: string;
  currency_basis: string;
  horizon_years: number;
  sourced_benchmarks: FinancialLayerMetrics;
  user_inputs: FinancialLayerMetrics;
  deterministic_outputs: FinancialLayerMetrics;
  required_measurements: string[];
  is_illustrative: boolean;
}

export interface AuditEvent {
  event_id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  actor: string;
  detail: string;
  created_at: string;
}

export interface OpportunitySummary {
  opportunity_id: string;
  title: string;
  sector: string;
  corridor: string;
  summary: string;
  primary_hs_codes: string[];
  trl_scale: ScaleTier;
  score_status: "scored" | "insufficient_evidence";
  attractiveness_score: number | null;
  confidence_score: number;
  blocking_risk_flags: string[];
  needs_human_review: boolean;
  is_illustrative: boolean;
}

export interface OpportunityDetail {
  opportunity_id: string;
  title: string;
  sector: string;
  corridor: string;
  problem_statement: string;
  summary: string;
  primary_hs_codes: string[];
  trl_scale: ScaleTier;
  needs_human_review: boolean;
  unknowns: string[];
  validation_checklist: string[];
  score: OpportunityScore;
  sources: SourceRecord[];
  findings: EvidenceFinding[];
  trade_observations: TradeObservation[];
  process_routes: ProcessRoute[];
  financial_scenarios: FinancialScenario[];
  audit_events: AuditEvent[];
  is_illustrative: boolean;
}

export interface ReviewQueueItem {
  item_id: string;
  kind: "conflict" | "stale_source" | "evidence_gate" | "missing_economics";
  title: string;
  reason: string;
  target_href: string;
  severity: "high" | "medium" | "info";
}

export interface CommandCentreData {
  is_illustrative: boolean;
  generated_at_utc: string;
  total_opportunities: number;
  scored_opportunities: number;
  insufficient_evidence_opportunities: number;
  findings_needing_review: number;
  conflicting_claims_count: number;
  stale_sources_count: number;
  review_queue: ReviewQueueItem[];
  top_import_signals: TradeObservation[];
  opportunities: OpportunitySummary[];
}

export interface CitationRef {
  finding_id: string;
  title: string;
  claim_type: ClaimType;
  claim: string;
  value: number | string | null;
  unit: string | null;
  source_id: string;
  source_title: string;
  publisher: string;
  publication_date: string | null;
  retrieved_at: string;
  opportunity_id: string | null;
  has_conflict: boolean;
  is_illustrative: boolean;
}

export interface ResearchAskResponse {
  question: string;
  evidence_status: "grounded" | "insufficient_evidence";
  answer: string;
  citations: CitationRef[];
  conflicting_claims_detected: boolean;
  unknowns_noted: string[];
  provider_used: string;
  is_illustrative: boolean;
}

export interface ResearchNote {
  note_id: string;
  owner_id?: string;
  title: string;
  body: string;
  pinned_finding_ids: string[];
  opportunity_id: string | null;
  created_at: string;
  updated_at?: string | null;
  is_illustrative: boolean;
}

export interface PinnedEvidence {
  pin_id: string;
  owner_id: string;
  finding_id: string;
  note: string | null;
  created_at: string;
  finding: EvidenceFinding | null;
}

export interface CompareSelection {
  owner_id: string;
  opportunity_ids: string[];
  updated_at: string;
}

export interface ResearchHistoryItem extends ResearchAskResponse {
  query_id: string;
  owner_id: string;
  opportunity_id: string | null;
  created_at: string;
}

export interface PromoteCandidateResponse {
  candidate: OpportunitySummary;
  audit_event: AuditEvent;
}

export interface SankeyNode {
  name: string;
  layer: "origin" | "hs_chapter" | "product" | "application" | "buyer_sector";
  hs_code: string | null;
}

export interface SankeyLink {
  source: string;
  target: string;
  value: number;
  china_share_pct: number | null;
  hs_code: string;
  hs_revision: string;
  observation_ids: string[];
  source_id: string;
}

export interface ImportFlowData {
  period: string;
  available_periods: string[];
  available_hs_codes: string[];
  total_india_imports_usd_million: number;
  china_imports_usd_million: number;
  filtered_flow_usd_million: number;
  china_dependency_pct: number | null;
  is_illustrative: boolean;
  has_live_data: boolean;
  concordance_notes: string[];
  sankey_nodes: SankeyNode[];
  sankey_links: SankeyLink[];
  observations: TradeObservation[];
  sources: SourceRecord[];
}

export interface AgentRunRecord {
  run_id: string;
  agent_id: string;
  agent_name: string;
  charter_summary: string;
  status: "completed" | "failed";
  started_at: string;
  finished_at: string;
  duration_ms: number;
  provider_used: string;
  source_mode:
    | "curated_snapshot"
    | "un_comtrade_public_preview"
    | "un_comtrade_live"
    | "curated_recycling_corpus"
    | "openalex_live"
    | "curated_manufacturing_corpus"
    | "usgs_mcs_live";
  observations_ingested: number;
  findings_emitted: number;
  warnings: string[];
  audit_event_id: string;
  is_illustrative: boolean;
}

export interface ImportExposureSnapshot {
  hs_code: string;
  commodity_name: string;
  period: string;
  total_import_usd_million: number;
  china_import_usd_million: number;
  china_share_pct: number | null;
  source_id: string;
  is_illustrative: boolean;
}

export interface CircularFeedstockInput {
  route_id: string;
  route_name: string;
  material_name: string;
  trl_scale: ScaleTier;
  trl_level: number | null;
  recovery_yield_pct: number | null;
  purity_pct: number | null;
  meets_battery_grade_directly: boolean;
  purity_gap_notes: string;
  supply_availability_notes: string;
  source_id: string;
  is_illustrative: boolean;
}

export interface ManufacturingCandidateBrief {
  opportunity_id: string;
  priority_rank: number;
  product_name: string;
  hs_codes: string[];
  import_dependencies: ImportExposureSnapshot[];
  circular_feedstock_inputs: CircularFeedstockInput[];
  domestic_demand_signal: string;
  indian_incumbents: string[];
  chinese_competitive_advantages: string[];
  machinery_and_process_barriers: string[];
  specification_and_qualification_gaps: string[];
  policy_levers: string[];
  export_potential_note: string;
  capex_inr_crore: number | null;
  opex_status: "unknown" | "sourced";
  gross_margin_pct: number | null;
  operating_margin_pct: number | null;
  required_measurements: string[];
  score: OpportunityScore;
  last_verified_at: string;
  is_illustrative: boolean;
}

export interface ManufacturingEvaluationResponse {
  corridor_id: string;
  candidates: ManufacturingCandidateBrief[];
  routes: ProcessRoute[];
  material_links: MaterialMarketLink[];
  findings: EvidenceFinding[];
  sources: SourceRecord[];
}

export interface SharedPipelineRunResponse {
  pipeline_run_id: string;
  corridor_id: string;
  executed_at: string;
  agent_runs: AgentRunRecord[];
  import_observations_count: number;
  recycling_routes_count: number;
  manufacturing_candidates_count: number;
  material_links_count: number;
  has_live_trade_data: boolean;
  warnings: string[];
}

export interface MaterialToMarketNode {
  entity_id: string;
  label: string;
  node_role:
    | "import_flow"
    | "domestic_demand"
    | "recycling_feedstock"
    | "recovery_route"
    | "recovered_material"
    | "manufacturing_product"
    | "policy_lever"
    | "end_market";
  agent_id: string;
  hs_code: string | null;
  trl_scale: ScaleTier | null;
  source_ids: string[];
  finding_ids: string[];
  key_metrics: Record<string, unknown>;
  unknown_metrics: string[];
  last_verified_at: string | null;
  is_illustrative: boolean;
}

export interface HydratedMaterialLink extends MaterialMarketLink {
  from_label: string;
  to_label: string;
  source_title: string;
  source_url: string;
  publication_date: string | null;
  freshness: FreshnessState;
}

export interface MaterialToMarketChainResponse {
  corridor_id: string;
  corridor_title: string;
  generated_at: string;
  has_live_trade_data: boolean;
  nodes: MaterialToMarketNode[];
  links: HydratedMaterialLink[];
  trade_observations: TradeObservation[];
  recycling_routes: ProcessRoute[];
  manufacturing_routes: ProcessRoute[];
  manufacturing_candidates: ManufacturingCandidateBrief[];
  findings: EvidenceFinding[];
  sources: SourceRecord[];
  boundary_warnings: string[];
}

export interface FindingReviewRequest {
  status: "validated" | "needs_validation" | "rejected" | "superseded";
  reviewer: string;
  rationale: string;
  superseded_by_finding_id?: string | null;
}

export interface FindingReviewResponse {
  finding: EvidenceFinding;
  audit_event: AuditEvent;
}

export interface DuplicateRecordItem {
  record_type: "finding" | "opportunity";
  record_id: string;
  title: string;
  agent_or_sector: string;
  source_id: string | null;
  status: string;
  is_illustrative: boolean;
}

export interface DuplicateCluster {
  cluster_id: string;
  record_type: "finding" | "opportunity";
  similarity_score: number;
  match_reasons: string[];
  recommended_action:
    | "review_and_supersede_if_redundant"
    | "preserve_side_by_side_conflict"
    | "link_as_related_corridor";
  items: DuplicateRecordItem[];
}

export interface DeduplicationReport {
  generated_at: string;
  finding_clusters: DuplicateCluster[];
  opportunity_clusters: DuplicateCluster[];
  canonical_aliases_checked: number;
  auto_merged_count: number;
}

export type OpportunityApprovalAction =
  | "approve_for_feasibility"
  | "request_more_evidence"
  | "reject_candidate"
  | "clear_review_gate";

export interface OpportunityApprovalRequest {
  action: OpportunityApprovalAction;
  reviewer: string;
  rationale: string;
  override_gate: boolean;
  override_justification?: string | null;
}

export interface OpportunityApprovalResponse {
  opportunity: OpportunitySummary;
  gate_overridden: boolean;
  active_blockers: string[];
  audit_event: AuditEvent;
}

export interface ScoreScenarioRequest {
  scenario_name: string;
  weight_overrides: Record<OpportunityDimensionKey, number>;
}

export interface ScoreScenarioResponse {
  opportunity_id: string;
  scenario_name: string;
  baseline_score: OpportunityScore;
  simulated_score: OpportunityScore;
  delta_attractiveness: number | null;
  baseline_mutated: boolean;
}

export type ClusterPresetId =
  | "custom"
  | "gidc_gujarat"
  | "midc_maharashtra"
  | "sipcot_tamil_nadu";

export type PowerSourceType = "grid_industrial" | "re_open_access";

export interface FeasibilityAssumptionsInput {
  currency_basis: string;
  horizon_years: number;
  usd_inr_rate: number | null;
  annual_feedstock_capacity_tpa: number | null;
  year1_utilization_pct: number;
  year2_utilization_pct: number;
  year3_plus_utilization_pct: number;
  recovery_yield_pct: number | null;
  product_purity_pct: number | null;
  selling_price_inr_per_tonne: number | null;
  selling_price_usd_per_tonne: number | null;
  capex_inr_crore: number | null;
  cluster_preset: ClusterPresetId;
  land_lease_inr_lakh_per_year: number | null;
  feedstock_cost_inr_per_tonne: number | null;
  reagent_cost_inr_per_tonne: number | null;
  power_source: PowerSourceType;
  power_kwh_per_tonne: number | null;
  power_tariff_inr_per_kwh: number | null;
  logistics_inr_per_tonne: number | null;
  fixed_om_inr_crore_per_year: number | null;
  corporate_tax_rate_pct: number;
  depreciation_years: number;
  receivable_days: number;
  inventory_days: number;
  payable_days: number;
  gst_itc_lag_days: number;
  gst_rate_pct: number;
  wacc_pct: number;
}

export interface YearlyCashFlowRow {
  year: number;
  utilization_pct: number;
  feedstock_tonnes: number;
  recovered_output_tonnes: number;
  revenue_inr_crore: number;
  variable_opex_inr_crore: number;
  fixed_opex_inr_crore: number;
  ebitda_inr_crore: number;
  depreciation_inr_crore: number;
  ebit_inr_crore: number;
  tax_inr_crore: number;
  working_capital_level_inr_crore: number;
  delta_working_capital_inr_crore: number;
  capex_outflow_inr_crore: number;
  free_cash_flow_inr_crore: number;
  cumulative_fcf_inr_crore: number;
  discounted_fcf_inr_crore: number;
  cumulative_discounted_fcf_inr_crore: number;
}

export interface UnitEconomicsSteadyState {
  steady_state_year: number;
  annual_feedstock_tonnes: number;
  annual_recovered_tonnes: number;
  effective_selling_price_inr_per_tonne: number;
  revenue_inr_crore: number;
  feedstock_opex_inr_crore: number;
  reagent_opex_inr_crore: number;
  power_opex_inr_crore: number;
  logistics_opex_inr_crore: number;
  fixed_om_and_lease_inr_crore: number;
  total_opex_inr_crore: number;
  cost_per_recovered_tonne_inr: number;
  ebitda_inr_crore: number;
  gross_margin_pct: number;
  ebitda_margin_pct: number;
  gst_working_capital_tieup_inr_crore: number;
}

export interface BreakEvenResult {
  status: "achievable" | "unachievable_negative_contribution" | "insufficient_data";
  contribution_margin_inr_per_feedstock_tonne: number | null;
  break_even_annual_feedstock_tonnes: number | null;
  break_even_annual_output_tonnes: number | null;
  break_even_utilization_pct: number | null;
  note: string;
}

export interface TornadoBar {
  parameter_key: string;
  parameter_label: string;
  base_value_display: string;
  swing_pct: number;
  low_input_npv_inr_crore: number;
  high_input_npv_inr_crore: number;
  low_case_irr_pct: number | null;
  high_case_irr_pct: number | null;
  npv_spread_inr_crore: number;
}

export interface IrrComputation {
  irr_pct: number | null;
  status:
    | "unique_solution"
    | "multiple_sign_changes_ambiguous"
    | "no_real_root"
    | "insufficient_data";
  sign_changes_count: number;
  note: string;
}

export interface FeasibilityComputeRequest {
  opportunity_id: string;
  scenario_name: string;
  save_scenario: boolean;
  assumptions: FeasibilityAssumptionsInput;
}

export interface FeasibilityScenarioDetail {
  scenario_id: string | null;
  opportunity_id: string;
  scenario_name: string;
  evaluation_status: "evaluated" | "insufficient_data";
  currency_basis: string;
  horizon_years: number;
  sourced_benchmarks: FinancialLayerMetrics;
  assumptions: FeasibilityAssumptionsInput;
  deterministic_outputs: FinancialLayerMetrics;
  irr_detail: IrrComputation;
  npv_inr_crore: number | null;
  payback_years: number | null;
  discounted_payback_years: number | null;
  steady_state_unit_economics: UnitEconomicsSteadyState | null;
  break_even: BreakEvenResult;
  cashflow_schedule: YearlyCashFlowRow[];
  tornado_sensitivity: TornadoBar[];
  required_measurements: string[];
  disclosure_notes: string[];
  saved: boolean;
  is_illustrative: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface ClusterBenchmarkPreset {
  preset_id: ClusterPresetId;
  label: string;
  state: string;
  grid_tariff_inr_per_kwh: number;
  re_open_access_tariff_inr_per_kwh: number;
  typical_land_lease_inr_lakh_per_year: number;
  disclosure_note: string;
}

export interface SourcedContextNote {
  source_domain: "trade" | "recycling_route" | "manufacturing_route" | "finding";
  reference_id: string;
  title: string;
  metric_summary: string;
  source_id: string | null;
  is_illustrative: boolean;
}

export interface FeasibilityContextResponse {
  opportunity: OpportunitySummary;
  sourced_benchmarks: FinancialLayerMetrics;
  sourced_signals: SourcedContextNote[];
  required_measurements: string[];
  cluster_presets: ClusterBenchmarkPreset[];
  saved_scenarios: FeasibilityScenarioDetail[];
}


export type SectorVertical =
  | "li_ion_battery"
  | "solar_pv"
  | "critical_minerals"
  | "copper_alu_silver_ree"
  | "ewaste_pcb";

export interface ExternalSourceRegistryItem {
  source_key: string;
  display_name: string;
  domain: string;
  authority: string;
  base_url: string;
  access_mechanism: "official_api" | "bulk_download" | "document_parse" | "manual_import";
  license_classification: string;
  auth_env_var: string | null;
  cadence: Cadence;
  rate_limit_spec: string | null;
  access_restriction_note: string | null;
  is_enabled: boolean;
  auth_configured: boolean;
  last_sync_at: string | null;
  last_sync_status: string;
  last_sync_summary: string | null;
  freshness: FreshnessState;
  cursor_state: Record<string, unknown>;
}

export interface ExternalSyncRunItem {
  sync_run_id: string;
  source_key: string;
  endpoint_or_file: string;
  access_mechanism: "official_api" | "bulk_download" | "document_parse" | "manual_import";
  query_params: Record<string, unknown>;
  content_hash: string | null;
  records_fetched: number;
  records_upserted: number;
  warnings: string[];
  status: string;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface HsConcordanceItem {
  hs_code_8: string;
  hs6_code: string;
  sector_vertical: SectorVertical;
  commodity_label: string;
  hs2022_code: string;
  hs2017_code: string | null;
  hs2012_code: string | null;
  split_merge_flag: "one_to_one" | "split_from_prior" | "new_in_hs2022";
  concordance_note: string;
  application_label: string | null;
  buyer_sector_label: string | null;
  policy_levers: string[];
  opportunity_id: string | null;
  is_active: boolean;
}

export interface HsConcordanceResolution {
  query_code: string;
  matched: boolean;
  exact_match: HsConcordanceItem | null;
  related_hs2022_targets: HsConcordanceItem[];
  resolution_note: string;
}

export interface TradeCorridorAnalyticsItem {
  hs_code: string;
  commodity_name: string;
  sector_vertical: string;
  period_range: string;
  latest_period: string | null;
  total_import_usd: number | null;
  total_export_usd: number | null;
  trade_balance_usd: number | null;
  china_import_usd: number | null;
  rest_of_world_import_usd: number | null;
  china_share_pct: number | null;
  normalized_import_tonnes: number | null;
  unit_value_usd_per_t: number | null;
  hhi_score: number | null;
  hhi_basis: "full_partner_disaggregation" | "lower_bound_china_vs_row" | "insufficient_data";
  cagr_pct: number | null;
  cagr_periods_used: number;
  cagr_note: string | null;
  rca_index: number | null;
  rca_note: string | null;
  mirror_reported_usd: number | null;
  mirror_gap_pct: number | null;
  concordance_flag: string | null;
  has_live_data: boolean;
}

export interface TradeAnalyticsResponse {
  generated_at: string;
  corridor_count: number;
  items: TradeCorridorAnalyticsItem[];
  methodology_notes: string[];
}

export type PolicyAuthority = "CPCB" | "MNRE" | "MHI" | "CBIC" | "BIS" | "MINISTRY_OF_MINES";
export type PolicyInstrumentType =
  | "epr"
  | "almm"
  | "pli"
  | "customs_tariff"
  | "qco"
  | "ncmm"
  | "mineral_auction";
export type PolicyReviewStatus = "needs_validation" | "validated" | "rejected";

export interface PolicyRegulationItem {
  regulation_id: string;
  authority: PolicyAuthority;
  instrument_type: PolicyInstrumentType;
  title: string;
  notification_ref: string;
  effective_date: string | null;
  hs_codes: string[];
  summary: string;
  obligation_or_rate: string | null;
  source_id: string;
  access_mechanism: "document_parse" | "manual_import" | "official_api" | "bulk_download";
  review_status: PolicyReviewStatus;
  is_illustrative: boolean;
}

export interface PolicyReviewRequest {
  review_status: PolicyReviewStatus;
  reviewer: string;
  rationale: string;
}


export interface UsgsSyncRequest {
  item_id?: string;
  strategic_only?: boolean;
}

export interface UsgsSyncResponse {
  sync_run_id: string;
  agent_run_id: string;
  source_url: string;
  content_hash: string;
  rows_parsed: number;
  findings_upserted: number;
  withheld_count: number;
  warnings: string[];
  error: string | null;
}

export interface MineralSupplyMatrixItem {
  mineral_slug: string;
  commodity_name: string;
  series_type: string;
  world_production_2023_t: number | null;
  world_production_2024_est_t: number | null;
  world_reserves_2024_t: number | null;
  world_capacity_2023_t: number | null;
  world_capacity_2024_est_t: number | null;
  top_producer_country: string | null;
  top_producer_share_pct: number | null;
  india_production_2023_t: number | null;
  india_production_2024_est_t: number | null;
  india_reserves_2024_t: number | null;
  withheld_or_na_count: number;
  total_findings_count: number;
  needs_validation_count: number;
  linked_hs_codes: string[];
  india_cy2024_import_usd_m: number | null;
  is_illustrative: boolean;
}

export interface MineralSupplyMatrixResponse {
  generated_at: string;
  mineral_count: number;
  total_findings: number;
  items: MineralSupplyMatrixItem[];
  methodology_notes: string[];
}

export interface IbmSourceStatusItem {
  source_key: "src-reg-ibm-myb" | "src-reg-ibm-nmi" | string;
  display_name: string;
  source_status: "IMPORT_BASED" | "LIVE_VERIFIED" | "FAILED" | "ADAPTER_ONLY";
  last_sync_at: string | null;
  last_sync_status: string;
  reporting_periods: string[];
  imported_records_count: number;
  needs_validation_count: number;
  validated_count: number;
  extraction_warnings: string[];
}

export interface IbmFindingSummaryItem {
  finding_id: string;
  source_key: string;
  mineral_slug: string;
  mineral_label: string;
  stage_category: string;
  claim_type: string;
  geography: string;
  period: string;
  value_text: string | null;
  unit: string | null;
  status: string;
  evidence_excerpt_or_location: string;
  limitations: string;
  is_illustrative: boolean;
}

export interface IndiaVsUsgsDossierItem {
  mineral_slug: string;
  mineral_label: string;
  usgs_series_count: number;
  usgs_india_prod_2023_t: number | null;
  usgs_india_reserves_2024_t: number | null;
  indian_reserve_findings_count: number;
  indian_resource_findings_count: number;
  indian_production_findings_count: number;
  auction_and_kabil_count: number;
  basis_note: string;
}

export interface IbmMineralsStatusResponse {
  generated_at: string;
  sources: IbmSourceStatusItem[];
  total_ibm_findings: number;
  needs_validation_count: number;
  validated_count: number;
  findings: IbmFindingSummaryItem[];
  ncmm_policies_count: number;
  auction_blocks_count: number;
  kabil_disclosures_count: number;
  gsi_ngdr_reports_count: number;
  india_vs_usgs_dossier: IndiaVsUsgsDossierItem[];
  methodology_notes: string[];
}

export interface IbmIngestRequest {
  source_key: "src-reg-ibm-myb" | "src-reg-ibm-nmi";
  document_title: string;
  source_url?: string;
  publication_year?: number;
  csv_text?: string;
  xlsx_base64?: string;
  pdf_base64?: string;
}

export interface IbmIngestResponse {
  sync_run_id: string;
  agent_run_id: string;
  source_key: string;
  source_id: string;
  extraction_method: string;
  extraction_status: "completed" | "partial" | "manual_review_required" | "failed";
  content_hash: string;
  document_changed: boolean;
  rows_extracted: number;
  rows_rejected: number;
  findings_upserted: number;
  manual_review_count: number;
  warnings: string[];
  rejected_reasons: string[];
  is_illustrative: boolean;
}
