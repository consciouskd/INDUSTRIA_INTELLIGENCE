"""Runtime Agent 3: Manufacturing Opportunity Intelligence (Li-ion/cathode priority)."""

import time
from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.agents.advanced_recycling import (
    AGENT_ID as RECYCLING_AGENT_ID,
)
from app.agents.advanced_recycling import (
    CORRIDOR_LI_ION_LFP,
    run_advanced_recycling_agent,
)
from app.agents.import_intelligence import (
    SNAPSHOT_SOURCES,
    build_snapshot_observations,
    run_import_intelligence_agent,
)
from app.providers.base import MockModelProvider, ModelProvider
from app.schemas.domain import (
    AgentRunRecordSchema,
    AuditEventSchema,
    CanonicalEntitySchema,
    CircularFeedstockInputSchema,
    EvidenceFindingSchema,
    FinancialLayerMetrics,
    FinancialScenarioSchema,
    ImportExposureSnapshotSchema,
    ManufacturingCandidateBriefSchema,
    ManufacturingEvaluationResponse,
    ManufacturingRunRequest,
    MaterialMarketLinkSchema,
    OpportunityDetailSchema,
    ProcessRouteSchema,
    ProcessStageSchema,
    SourceRecordSchema,
    TradeObservationSchema,
)
from app.services.agent_store import (
    load_entities_from_db,
    load_material_links_from_db,
    load_process_routes_from_db,
    persist_graph_agent_batch,
)
from app.services.scoring import DimensionInput, evaluate_opportunity_score
from app.services.trade_store import (
    load_agent_runs_from_db,
    load_findings_from_db,
    load_sources_from_db,
    load_trade_observations_from_db,
    seed_baseline_trade_snapshot,
)
from app.services.validation import compute_freshness_state

AGENT_ID = "manufacturing_opportunity"
AGENT_NAME = "Manufacturing Opportunity Intelligence"
AGENT_CHARTER = (
    "Evaluate domestic Indian manufacturing opportunities substituting Chinese imports, "
    "prioritising downstream consumption of Agent 2 recovered materials while accounting "
    "for purity specs, OEM qualification timelines, processing barriers, policy levers, and "
    "strictly zero fabricated CAPEX/OPEX or margins."
)
CADENCE = "weekly"
CORRIDOR_MFG_BATTERY = "corridor-li-ion-lfp"
BASELINE_TIMESTAMP = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)

MANUFACTURING_ENTITIES: list[CanonicalEntitySchema] = [
    CanonicalEntitySchema(
        entity_id="ent-mfg-li-refining",
        entity_type="process_route",
        canonical_name="Battery-Grade Li2CO3 / LiOH·H2O Polishing & Conversion Line",
        canonical_code="MFG-LI-REFINING",
        aliases=["lithium salt polishing", "battery-grade Li2CO3/LiOH plant"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mfg-pcam",
        entity_type="product",
        canonical_name="Iron Phosphate (FePO4) & Cathode Precursor (pCAM)",
        canonical_code="MFG-LFP-PCAM",
        aliases=["FePO4 precursor", "LFP pCAM"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mfg-lfp-cam",
        entity_type="product",
        canonical_name="LFP (LiFePO4) Cathode Active Material (CAM)",
        canonical_code="MFG-LFP-CAM",
        aliases=["LFP cathode powder", "domestic LFP CAM"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mfg-cell-acc",
        entity_type="product",
        canonical_name="Domestic LFP Li-ion Cell Manufacturing (PLI ACC)",
        canonical_code="MFG-CELL-ACC",
        aliases=["Indian Li-ion cells", "GWh ACC cell fab"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mkt-ev-bess-in",
        entity_type="facility_cluster",
        canonical_name="Indian EV 2W/3W/4W & Grid BESS Domestic Demand",
        canonical_code="MKT-IN-EV-BESS",
        aliases=["India EV & BESS OEMs"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mkt-export-global",
        entity_type="facility_cluster",
        canonical_name="Non-FEOC Export Supply Chains (EU / US / Asia)",
        canonical_code="MKT-EXPORT-NON-FEOC",
        aliases=["EU/US non-FEOC cathode & precursor exports"],
    ),
]

MANUFACTURING_SOURCES: list[SourceRecordSchema] = [
    SourceRecordSchema(
        source_id="src-mfg-pli-acc-01",
        canonical_url="https://example.invalid/illustrative/mhi-pli-acc-customs-levers",
        title="[CURATED] MHI PLI ACC, Critical Minerals Mission & Customs Tariff Landscape",
        publisher="Industria Curated Indian Industrial Policy Reference",
        source_type="curated_policy_reference",
        cadence="monthly",
        publication_date=date(2026, 10, 15),
        retrieved_at=BASELINE_TIMESTAMP,
        content_hash="sha256:curated_mfg_policy_v1",
        license_notes=(
            "Qualitative policy structure; firm-level subsidy awards verified per tender."
        ),
        quality_tier="primary_official",
        limitations="Commercial domestic cell/CAM EBITDA margins depend on unquoted utilities.",
    ),
    SourceRecordSchema(
        source_id="src-mfg-cathode-spec-02",
        canonical_url="https://example.invalid/illustrative/battery-grade-li-cathode-specs",
        title="[CURATED BENCHMARK] Battery-Grade Li2CO3/LiOH Purity & LFP Kiln Barriers",
        publisher="Industria Curated Process & Quality Reference",
        source_type="curated_technical_reference",
        cadence="annual",
        publication_date=date(2026, 10, 5),
        retrieved_at=BASELINE_TIMESTAMP,
        content_hash="sha256:curated_cathode_spec_v1",
        license_notes="Technical specification comparison vs. China integrated pCAM/CAM hubs.",
        quality_tier="industry_filing",
        limitations="Plant CAPEX/OPEX left unknown pending Indian EPC vendor quotes.",
    ),
]


def _extract_hs_exposures(
    observations: list[TradeObservationSchema],
    hs_codes: list[str],
) -> list[ImportExposureSnapshotSchema]:
    """Build verified HS import dependency snapshots preferring live non-illustrative periods."""
    snapshots: list[ImportExposureSnapshotSchema] = []
    for code in hs_codes:
        matching = [
            o
            for o in observations
            if o.hs_code == code and not o.origin_country.casefold().startswith("world")
        ]
        if not matching:
            continue
        live_rows = [o for o in matching if not o.is_illustrative]
        pool = live_rows or matching
        target_period = sorted({o.period for o in pool}, reverse=True)[0]
        period_rows = [o for o in pool if o.period == target_period]

        total_usd = sum(o.import_value_usd or 0.0 for o in period_rows)
        china_usd = sum(o.import_value_usd or 0.0 for o in period_rows if o.is_china)
        china_pct = round((china_usd / total_usd) * 100.0, 1) if total_usd > 0 else None
        rep = period_rows[0]
        snapshots.append(
            ImportExposureSnapshotSchema(
                hs_code=code,
                commodity_name=rep.commodity_name,
                period=target_period,
                total_import_usd_million=round(total_usd / 1_000_000.0, 2),
                china_import_usd_million=round(china_usd / 1_000_000.0, 2),
                china_share_pct=china_pct,
                source_id=rep.source_id,
                is_illustrative=rep.is_illustrative,
            )
        )
    return snapshots


def _extract_agent2_feedstock_inputs(
    recycling_routes: list[ProcessRouteSchema],
) -> list[CircularFeedstockInputSchema]:
    """Map actual Agent 2 routes to circular inputs without assuming battery-grade parity."""
    inputs: list[CircularFeedstockInputSchema] = []
    for route in recycling_routes:
        if route.route_id == "route-li-hydromet-commercial":
            refined = next((s for s in route.stages if s.stage_order in (6, 7)), None)
            inputs.append(
                CircularFeedstockInputSchema(
                    route_id=route.route_id,
                    route_name=route.route_name,
                    material_name=route.material_name,
                    trl_scale=route.trl_scale,
                    trl_level=route.trl_level,
                    recovery_yield_pct=refined.recovery_yield_pct if refined else None,
                    purity_pct=refined.purity_pct if refined else None,
                    meets_battery_grade_directly=False,
                    purity_gap_notes=(
                        "Produces ~99.2% technical Li2CO3 precipitate; requires secondary "
                        "ion-exchange/bicarbonation polishing to >=99.5%–99.9% battery grade "
                        "with Na/SO4 < 100 ppm and magnetic Fe/Cu < 10 ppm."
                    ),
                    supply_availability_notes=(
                        "Indian EOL black-mass supply under BWMR 2022 is ramping from early 2W/3W "
                        "and factory scrap volumes; covers only a partial share of GWh demand."
                    ),
                    source_id=route.source_id,
                    is_illustrative=route.is_illustrative,
                )
            )
        elif route.route_id == "route-lfp-direct-pilot":
            extracted = next((s for s in route.stages if s.stage_order == 5), None)
            product = next((s for s in route.stages if s.stage_order == 7), None)
            inputs.append(
                CircularFeedstockInputSchema(
                    route_id=route.route_id,
                    route_name=route.route_name,
                    material_name=route.material_name,
                    trl_scale=route.trl_scale,
                    trl_level=route.trl_level,
                    recovery_yield_pct=extracted.recovery_yield_pct if extracted else None,
                    purity_pct=product.purity_pct if product else None,
                    meets_battery_grade_directly=False,
                    purity_gap_notes=(
                        "Pilot/lab pathway (~98.5% product purity); Al/Cu impurity drift across "
                        "mixed EOL cells blocks direct OEM qualification without TRL 6–7 trials."
                    ),
                    supply_availability_notes=(
                        "Requires strict single-chemistry LFP factory scrap or robotic sorting."
                    ),
                    source_id=route.source_id,
                    is_illustrative=route.is_illustrative,
                )
            )
    return inputs


def _build_manufacturing_candidates(
    trade_obs: list[TradeObservationSchema],
    recycling_routes: list[ProcessRouteSchema],
    now: datetime,
) -> tuple[
    list[ManufacturingCandidateBriefSchema],
    list[OpportunityDetailSchema],
    list[ProcessRouteSchema],
    list[EvidenceFindingSchema],
    list[MaterialMarketLinkSchema],
]:
    src_map = {s.source_id: s for s in MANUFACTURING_SOURCES}
    exposures_2836_2825 = _extract_hs_exposures(trade_obs, ["28369100", "28252000"])
    exposures_8507 = _extract_hs_exposures(trade_obs, ["85076000"])
    feedstock_inputs = _extract_agent2_feedstock_inputs(recycling_routes)

    li_refining_feed = [f for f in feedstock_inputs if f.route_id == "route-li-hydromet-commercial"]
    all_battery_feeds = feedstock_inputs

    common_unknowns_list = [
        "CAPEX (INR Cr) for India greenfield facility pending EPC quotes",
        "Conversion OPEX & reagent/utility tariff per kg product",
        "Gross margin & operating EBITDA margin under Indian power/land benchmarks",
    ]
    empty_financial_metrics = FinancialLayerMetrics()

    def _make_unknown_scenario(opp_id: str, name: str) -> FinancialScenarioSchema:
        return FinancialScenarioSchema(
            scenario_id=f"fin-{opp_id}",
            scenario_name=name,
            currency_basis="Constant FY26 INR",
            horizon_years=10,
            sourced_benchmarks=empty_financial_metrics,
            user_inputs=empty_financial_metrics,
            deterministic_outputs=empty_financial_metrics,
            required_measurements=common_unknowns_list,
            is_illustrative=True,
        )

    specs: list[dict[str, object]] = [
        {
            "opportunity_id": "opp-mfg-li-refining-polishing",
            "priority_rank": 1,
            "product_name": "Battery-Grade Lithium Carbonate & Lithium Hydroxide Refining",
            "title": (
                "Battery-Grade Li2CO3 & LiOH·H2O Refining (Polishing Recycled & Primary Salts)"
            ),
            "sector": "Critical Minerals & Battery Materials",
            "hs_codes": ["28369100", "28252000"],
            "exposures": exposures_2836_2825,
            "circular_inputs": li_refining_feed,
            "demand": (
                "Current HS 28369100/28252000 imports remain modest relative to $2.8B finished "
                "cell imports because domestic CAM/pCAM lines are still commissioning; refining "
                "demand scales directly as PLI ACC gigafactories localise."
            ),
            "incumbents": [
                "Early domestic black-mass hydromet refiners producing technical intermediates",
                "Indian specialty-chemical salt & chlor-alkali operators (adjacent capability)",
            ],
            "china_advantages": [
                "Over 65%+ global Li chemical refining scale in Sichuan/Jiangxi with amortised ZLD",
                "Captive tolling contracts for spodumene and recycled black-mass salts",
            ],
            "barriers": [
                "Ion-exchange & CO2 polishing to drop Na/SO4 < 100 ppm and Fe/Cr/Ni < 10 ppm",
                "Zero Liquid Discharge (ZLD) Na2SO4 crystalliser CAPEX and brine disposal",
            ],
            "gaps": [
                "Agent 2 hydromet outputs (~99.2% Li2CO3) fail battery grade without polishing",
                (
                    "Formal BWMR 2022 black-mass tonnage cannot supply 100% of multi-ktpa "
                    "demand yet; requires dual brine/recycled feedstock design"
                ),
                "6–12 month chemical impurity lot-consistency qualification with cathode buyers",
            ],
            "policy": [
                "Critical Minerals Mission",
                "Customs duty exemptions on raw black mass / Li mineral concentrates",
                "BWMR 2022 EPR credits",
            ],
            "export": (
                "High strategic appeal for non-FEOC EU/US/Korean cathode buyers "
                "if trace-metal impurity specs are certified."
            ),
            "import_sub_score": 82.0,
            "gov_score": 78.0,
            "env_score": 76.0,
            "finding_id": "find-mfg-li-refining-01",
            "route_id": "route-mfg-li-polishing",
            "from_ent": "ent-mat-li2co3",
            "to_ent": "ent-mfg-li-refining",
            "rel": "supplies_manufacturing",
        },
        {
            "opportunity_id": "opp-mfg-lfp-pcam-precursor",
            "priority_rank": 2,
            "product_name": "Iron Phosphate (FePO4) & Cathode Precursor (pCAM) Synthesis",
            "title": "Domestic FePO4 & Battery Cathode Precursor (pCAM) Manufacturing",
            "sector": "Battery Materials & Specialty Chemicals",
            "hs_codes": ["28369100"],
            "exposures": exposures_2836_2825,
            "circular_inputs": li_refining_feed,
            "demand": (
                "Required domestic midstream bridge before LFP CAM plants can achieve PLI ACC "
                "domestic value addition without importing Chinese FePO4 precursors."
            ),
            "incumbents": [
                "Indian phosphoric acid & TiO2 sulfate-byproduct producers (potential FeSO4 feed)",
                "Specialty phosphate & chemical manufacturers evaluating battery purification",
            ],
            "china_advantages": [
                "Co-located fertilizer phosphoric acid, TiO2 waste FeSO4 & pCAM reactors",
                "Deep operational know-how on particle morphology (D50 & tap density control)",
            ],
            "barriers": [
                "Purifying fertilizer phosphoric acid & FeSO4 down to battery-grade trace metals",
                "Tight tap-density & BET surface-area control during precipitation and drying",
            ],
            "gaps": [
                "Consumes purified phosphoric/Fe precursors paired with Priority 1 Li2CO3 refining",
                "Qualification depends on matching Chinese morphology & moisture (<0.1%) specs",
            ],
            "policy": [
                "PLI ACC domestic value addition norms",
                "Chemical cluster (GIDC/MIDC) ZLD infrastructure support",
            ],
            "export": (
                "Attractive export bottleneck product as EU/US OEMs seek non-Chinese pCAM sources."
            ),
            "import_sub_score": 80.0,
            "gov_score": 74.0,
            "env_score": 70.0,
            "finding_id": "find-mfg-pcam-precursor-02",
            "route_id": None,
            "from_ent": "ent-mfg-li-refining",
            "to_ent": "ent-mfg-pcam",
            "rel": "supplies_manufacturing",
        },
        {
            "opportunity_id": "opp-mfg-lfp-cam-powder",
            "priority_rank": 3,
            "product_name": "LFP (LiFePO4) Cathode Active Material (CAM) Calcination",
            "title": "Domestic LFP Cathode Active Material (CAM) Manufacturing",
            "sector": "Battery Materials & Cathode Synthesis",
            "hs_codes": ["28369100", "28252000"],
            "exposures": exposures_2836_2825,
            "circular_inputs": all_battery_feeds,
            "demand": (
                "Strong domestic pull from Indian 2W/3W EVs and stationary BESS preferring "
                "cobalt-free LFP chemistry over high-nickel NMC."
            ),
            "incumbents": [
                "Limited commercial Indian LFP CAM capacity online; early pilots in qualification",
            ],
            "china_advantages": [
                ">95% global LFP CAM market concentration across Hunan/Guizhou/Sichuan gigaplants",
                "Low-cost domestic roller-hearth kilns, sand mills, and integrated FePO4 pipelines",
            ],
            "barriers": [
                "High-purity wet bead-milling, spray-drying & N2 roller-hearth kiln calcination",
                "Magnetic foreign-matter control (<50 ppb Fe/Cu) via magnetic traps & linings",
            ],
            "gaps": [
                (
                    "Consumes Priority 1 polished Li2CO3 (>=99.5%); Agent 2 direct LFP (TRL 5) "
                    "cannot replace virgin LFP CAM in commercial cells today"
                ),
                "12–18 month cell-level cycling, safety & thermal qualification by OEMs",
            ],
            "policy": ["PLI ACC localisation milestones", "Export diversification incentives"],
            "export": (
                "Non-FEOC LFP CAM export opportunity into European & North American BESS fabs."
            ),
            "import_sub_score": 86.0,
            "gov_score": 76.0,
            "env_score": 74.0,
            "finding_id": "find-mfg-lfp-cam-03",
            "route_id": "route-mfg-lfp-cam",
            "from_ent": "ent-mfg-pcam",
            "to_ent": "ent-mfg-lfp-cam",
            "rel": "supplies_manufacturing",
        },
        {
            "opportunity_id": "opp-mfg-lfp-cell-acc",
            "priority_rank": 4,
            "product_name": "Domestic LFP Li-ion Battery Cell Manufacturing (HS 85076000)",
            "title": "LFP Battery Cell Manufacturing & Import Substitution (HS 85076000)",
            "sector": "Clean Mobility & Energy Storage",
            "hs_codes": ["85076000"],
            "exposures": exposures_8507,
            "circular_inputs": all_battery_feeds,
            "demand": (
                "Directly targets India's largest battery import bottleneck (HS 85076000; verified "
                "live UN Comtrade CY2024 imports exceed $2.79B with 91.3% China concentration)."
            ),
            "incumbents": [
                "PLI ACC awardees & announced Indian GWh cell fabs commissioning phased lines",
                "Domestic battery pack assemblers (currently importing Chinese bare cells)",
            ],
            "china_advantages": [
                "100+ GWh single-site cell fabs amortising NMP recovery & dry-room capex",
                "Turnkey domestic electrode, winding/stacking, and electrolyte supply chains",
            ],
            "barriers": [
                "GWh CAPEX intensity, <-40°C dew-point dry rooms & initial yield scrap (10%–25%)",
                (
                    "Complete dependency on imported CAM, graphite, separator, and electrolyte "
                    "unless Priorities 1–3 scale domestically"
                ),
            ],
            "gaps": [
                (
                    "Circular feedstock initially relies on gigafactory electrode scrap "
                    "(commissioning rejects) before EOL EV packs return in volume"
                ),
                (
                    "India unit cell conversion cost ($/kWh) remains unverified until PLI ACC "
                    "lines hit steady-state utilisation"
                ),
            ],
            "policy": [
                "PLI ACC",
                "BCD 20% on cells/packs",
                "BWMR 2022 EPR",
                "PM E-DRIVE / BESS VGF",
            ],
            "export": (
                "Initially focused on Indian domestic EV/BESS import substitution "
                "before export competitiveness."
            ),
            "import_sub_score": 92.0,
            "gov_score": 84.0,
            "env_score": 72.0,
            "finding_id": "find-mfg-cell-acc-04",
            "route_id": None,
            "from_ent": "ent-mfg-lfp-cam",
            "to_ent": "ent-mfg-cell-acc",
            "rel": "supplies_manufacturing",
        },
    ]

    briefs: list[ManufacturingCandidateBriefSchema] = []
    opp_details: list[OpportunityDetailSchema] = []
    findings: list[EvidenceFindingSchema] = []
    links: list[MaterialMarketLinkSchema] = []

    mfg_routes = [
        ProcessRouteSchema(
            route_id="route-mfg-li-polishing",
            opportunity_id="opp-mfg-li-refining-polishing",
            agent_id=AGENT_ID,
            route_category="manufacturing",
            material_name="Battery-Grade Li2CO3 / LiOH·H2O",
            route_name=(
                "Bicarbonation Polishing + Ion-Exchange Refining of Recycled/Technical Salts"
            ),
            trl_scale="commercial",
            trl_level=8,
            feedstock_basis=(
                "Technical Li2CO3 (~99.2% from Agent 2 hydromet) or crude Li salts needing "
                "battery-grade purification (>=99.5%–99.9%)"
            ),
            recovery_definition=">=95% Li refining pass-through efficiency to battery spec",
            stages=[
                ProcessStageSchema(
                    stage_order=1,
                    stage_name="Feedstock dissolution & CO2 carbonation",
                    description="Solubilise 99.2% crude Li2CO3 with pressurised CO2 as LiHCO3.",
                    scale_tier="commercial",
                    chemicals_reagents=["CO2 gas", "DI water"],
                    unknown_metrics=["water_m3_per_t", "energy_kwh_per_t"],
                ),
                ProcessStageSchema(
                    stage_order=2,
                    stage_name="Chelating ion-exchange polishing",
                    description="Strip divalent Mg/Ca/Fe/Cu trace ions below 10 ppm limits.",
                    scale_tier="commercial",
                    purity_pct=99.7,
                    chemicals_reagents=["Chelating resin", "NaOH/HCl regeneration"],
                ),
                ProcessStageSchema(
                    stage_order=3,
                    stage_name="Thermal decomposition & drying",
                    description="Decompose purified LiHCO3 at ~90°C, centrifuge, and air-jet mill.",
                    scale_tier="commercial",
                    recovery_yield_pct=95.0,
                    purity_pct=99.6,
                ),
            ],
            entity_ids=["ent-mat-li2co3", "ent-mfg-li-refining"],
            reagents=["CO2", "DI Water", "Chelating Ion-Exchange Resin"],
            machinery=[
                "Pressurised carbonation reactors",
                "Multi-column chelating ion-exchange skid",
                "Thermal decomposition crystalliser & jet-mill classifier",
            ],
            emissions_effluent_notes="Closed-loop CO2 recycle + dilute brine to ZLD evaporator.",
            capex_basis={"status": "unknown", "required_measurements": common_unknowns_list},
            opex_basis={"status": "unknown", "required_measurements": common_unknowns_list},
            boundary_notes="Polishing yield assumes feed Fe/Al < 0.2%; high-F feeds add cost.",
            last_verified_at=now,
            source_id="src-mfg-cathode-spec-02",
            source_title=src_map["src-mfg-cathode-spec-02"].title,
            source_url=src_map["src-mfg-cathode-spec-02"].canonical_url,
            publication_date=src_map["src-mfg-cathode-spec-02"].publication_date,
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
        ProcessRouteSchema(
            route_id="route-mfg-lfp-cam",
            opportunity_id="opp-mfg-lfp-cam-powder",
            agent_id=AGENT_ID,
            route_category="manufacturing",
            material_name="Battery-Grade LFP Cathode Active Material (LiFePO4)",
            route_name="Carbothermal Solid-State / Wet Bead-Milling & Inert Kiln Calcination",
            trl_scale="commercial",
            trl_level=8,
            feedstock_basis="Battery-grade Li2CO3 (>=99.5%) + battery-grade FePO4 + glucose carbon",
            recovery_definition="Active cathode mass yield per stoichiometric Li/FePO4 charge",
            stages=[
                ProcessStageSchema(
                    stage_order=1,
                    stage_name="Sub-micron wet bead milling",
                    description="Grind Li2CO3 + FePO4 + carbon source to D50 ~300–500 nm.",
                    scale_tier="commercial",
                    unknown_metrics=["energy_kwh_per_t", "water_m3_per_t"],
                ),
                ProcessStageSchema(
                    stage_order=2,
                    stage_name="Spray drying & granulation",
                    description="Produce homogeneous spherical precursors with moisture < 0.3%.",
                    scale_tier="commercial",
                    purity_pct=99.5,
                ),
                ProcessStageSchema(
                    stage_order=3,
                    stage_name="Inert roller-hearth kiln & demagnetisation",
                    description=(
                        "N2 sintering at 680–760°C, jet milling, and multi-stage magnetic "
                        "separation (< 50 ppb magnetic Fe)."
                    ),
                    scale_tier="commercial",
                    recovery_yield_pct=97.0,
                    purity_pct=99.5,
                ),
            ],
            entity_ids=["ent-mfg-pcam", "ent-mfg-lfp-cam"],
            reagents=["Battery-grade Li2CO3", "Battery-grade FePO4", "Glucose / PEG", "N2 gas"],
            machinery=[
                "Zirconia-lined wet bead mills",
                "Closed-cycle spray dryer",
                "N2 roller-hearth kilns & electromagnetic traps",
            ],
            emissions_effluent_notes="Zero-iron piping & N2 exhaust recovery required.",
            capex_basis={"status": "unknown", "required_measurements": common_unknowns_list},
            opex_basis={"status": "unknown", "required_measurements": common_unknowns_list},
            boundary_notes="Commercial global CAM flowsheet; Indian utility OPEX unquoted.",
            last_verified_at=now,
            source_id="src-mfg-cathode-spec-02",
            source_title=src_map["src-mfg-cathode-spec-02"].title,
            source_url=src_map["src-mfg-cathode-spec-02"].canonical_url,
            publication_date=src_map["src-mfg-cathode-spec-02"].publication_date,
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
    ]

    for idx, sp in enumerate(specs, start=1):
        opp_id = str(sp["opportunity_id"])
        finding_id = str(sp["finding_id"])
        exposures: list[ImportExposureSnapshotSchema] = sp["exposures"]  # type: ignore[assignment]
        circ_inputs: list[CircularFeedstockInputSchema] = sp["circular_inputs"]  # type: ignore[assignment]
        has_live_trade = any(not e.is_illustrative for e in exposures)

        exp_note = (
            ", ".join(
                f"HS {e.hs_code} ({e.period}, "
                f"{'live' if not e.is_illustrative else 'illustrative'}): "
                f"${e.total_import_usd_million}M total, {e.china_share_pct}% China"
                for e in exposures
            )
            or "No matching HS import record found."
        )
        feed_note = (
            "; ".join(
                f"{c.material_name} ({c.trl_scale}, purity={c.purity_pct}% — "
                "does NOT meet battery grade without polishing)"
                for c in circ_inputs
            )
            or "No circular feedstock linked."
        )

        # Canonical v1.1 scoring: omit unsourced profitability/capital/mfg cost so gate locks!
        score = evaluate_opportunity_score(
            dimension_inputs=[
                DimensionInput(
                    dimension="import_substitution_potential",
                    score=float(sp["import_sub_score"]),  # type: ignore[arg-type]
                    evidence_ids=[finding_id],
                    rationale=f"Grounded in Agent 1 import exposure: {exp_note}",
                ),
                DimensionInput(
                    dimension="environmental_impact",
                    score=float(sp["env_score"]),  # type: ignore[arg-type]
                    evidence_ids=[finding_id],
                    rationale=f"Circular feedstock integration path: {feed_note}",
                ),
                DimensionInput(
                    dimension="government_support",
                    score=float(sp["gov_score"]),  # type: ignore[arg-type]
                    evidence_ids=[finding_id],
                    rationale=f"Supported by {', '.join(sp['policy'])}",  # type: ignore[arg-type]
                ),
            ],
            finding_confidences=[0.74 if has_live_trade else 0.64],
            trl_scale="commercial",
            calculated_at=now,
        )

        briefs.append(
            ManufacturingCandidateBriefSchema(
                opportunity_id=opp_id,
                priority_rank=int(sp["priority_rank"]),  # type: ignore[arg-type]
                product_name=str(sp["product_name"]),
                hs_codes=list(sp["hs_codes"]),  # type: ignore[arg-type]
                import_dependencies=exposures,
                circular_feedstock_inputs=circ_inputs,
                domestic_demand_signal=str(sp["demand"]),
                indian_incumbents=list(sp["incumbents"]),  # type: ignore[arg-type]
                chinese_competitive_advantages=list(sp["china_advantages"]),  # type: ignore[arg-type]
                machinery_and_process_barriers=list(sp["barriers"]),  # type: ignore[arg-type]
                specification_and_qualification_gaps=list(sp["gaps"]),  # type: ignore[arg-type]
                policy_levers=list(sp["policy"]),  # type: ignore[arg-type]
                export_potential_note=str(sp["export"]),
                capex_inr_crore=None,
                opex_status="unknown",
                gross_margin_pct=None,
                operating_margin_pct=None,
                required_measurements=common_unknowns_list,
                score=score,
                last_verified_at=now,
                is_illustrative=not has_live_trade,
            )
        )

        matching_routes = [r for r in mfg_routes if r.opportunity_id == opp_id]
        src_obj = src_map["src-mfg-pli-acc-01"]
        finding = EvidenceFindingSchema(
            finding_id=finding_id,
            agent_id=AGENT_ID,
            run_id="pending-run-id",
            title=f"[AGENT 3 PRIORITY {idx}] {sp['title']}",
            summary=f"Links Agent 1 ({exp_note}) with Agent 2 ({feed_note}); CAPEX/OPEX unknown.",
            category="manufacturing_opportunity",
            geography="India",
            entity_ids=[str(sp["to_ent"])],
            claim_type="analyst_judgement",
            claim=(
                f"{sp['title']}: {sp['demand']} Circular link: {feed_note}. "
                "Manufacturing CAPEX, OPEX, and margins remain explicitly unknown."
            ),
            value=exposures[0].china_share_pct if exposures else None,
            unit="%_china_import_share" if exposures else None,
            period=exposures[0].period if exposures else "FY26",
            event_date=date(2026, 11, 28),
            source_id=src_obj.source_id,
            source_url=src_obj.canonical_url,
            source_title=src_obj.title,
            publisher=src_obj.publisher,
            publication_date=src_obj.publication_date,
            retrieved_at=BASELINE_TIMESTAMP,
            evidence_excerpt_or_location=f"Agent 3 Priority {idx} Synthesis",
            source_quality="Agent 1 verified/curated trade + Agent 2 flowsheet + policy schema",
            confidence_score=score.confidence_score,
            confidence_rationale=(
                "High visibility on import exposure & purity gaps; unit economics unknown."
            ),
            limitations="; ".join(list(sp["gaps"])[:2]),  # type: ignore[arg-type]
            next_validation_step=(
                "Collect Indian vendor EPC CAPEX/OPEX quotes & OEM cycle qualification plan."
            ),
            status="needs_validation",
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "monthly", now=now),
            is_illustrative=True,
        )
        findings.append(finding)

        opp_details.append(
            OpportunityDetailSchema(
                opportunity_id=opp_id,
                title=str(sp["title"]),
                sector=str(sp["sector"]),
                corridor="India Battery & Cathode Import Substitution",
                problem_statement=str(sp["demand"]),
                summary=(
                    f"Priority {idx} manufacturing opportunity linking Agent 1 HS exposure "
                    f"and Agent 2 recovered salts with strict purity/qualification gating."
                ),
                primary_hs_codes=list(sp["hs_codes"]),  # type: ignore[arg-type]
                trl_scale="commercial",
                needs_human_review=True,
                unknowns=[*common_unknowns_list, *list(sp["gaps"])],  # type: ignore[arg-type]
                validation_checklist=[
                    "Obtain EPC CAPEX/OPEX & state utility quote in Feasibility Lab",
                    "Verify recovered salt impurity limits (<100 ppm Na/SO4, <10 ppm Fe/Cu)",
                    "Secure OEM electrochemical qualification agreement",
                ],
                score=score,
                sources=list(MANUFACTURING_SOURCES),
                findings=[finding],
                trade_observations=[],
                process_routes=matching_routes,
                financial_scenarios=[
                    _make_unknown_scenario(
                        opp_id, f"{sp['product_name']} (Baseline Unknown Economics)"
                    )
                ],
                audit_events=[],
                is_illustrative=True,
            )
        )

        links.append(
            MaterialMarketLinkSchema(
                link_id=f"link-mfg-{idx:02d}-{opp_id}",
                corridor_id=CORRIDOR_MFG_BATTERY,
                from_entity_id=str(sp["from_ent"]),
                to_entity_id=str(sp["to_ent"]),
                relationship_type=sp["rel"],  # type: ignore[arg-type]
                stage_order=5 + idx,
                stage_label=f"Priority {idx}: {sp['product_name']}",
                agent_id=AGENT_ID,
                run_id="pending-run-id",
                route_id=sp["route_id"],  # type: ignore[arg-type]
                opportunity_id=opp_id,
                source_id="src-mfg-cathode-spec-02",
                finding_ids=[finding_id],
                claim_type="analyst_judgement",
                confidence_score=score.confidence_score,
                assumptions=list(sp["gaps"]),  # type: ignore[arg-type]
                last_verified_at=now,
                is_illustrative=True,
            )
        )

    # Downstream Indian EV/BESS & Export Market links plus HS 85076000 import substitution
    links.extend(
        [
            MaterialMarketLinkSchema(
                link_id="link-mfg-05-in-ev-market",
                corridor_id=CORRIDOR_MFG_BATTERY,
                from_entity_id="ent-mfg-cell-acc",
                to_entity_id="ent-mkt-ev-bess-in",
                relationship_type="targets_market",
                stage_order=10,
                stage_label="Supplies Indian EV 2W/3W/4W & Grid BESS OEM demand",
                agent_id=AGENT_ID,
                run_id="pending-run-id",
                route_id=None,
                opportunity_id="opp-mfg-lfp-cell-acc",
                source_id="src-mfg-pli-acc-01",
                finding_ids=["find-mfg-cell-acc-04"],
                claim_type="estimate",
                confidence_score=0.66,
                assumptions=["Domestic GWh ACC cell yields stabilise post-commissioning"],
                last_verified_at=now,
                is_illustrative=True,
            ),
            MaterialMarketLinkSchema(
                link_id="link-mfg-06-sub-8507",
                corridor_id=CORRIDOR_MFG_BATTERY,
                from_entity_id="ent-mfg-cell-acc",
                to_entity_id="ent-hs-85076000",
                relationship_type="substitutes_import",
                stage_order=11,
                stage_label="Substitutes Chinese HS 85076000 cell & battery pack imports",
                agent_id=AGENT_ID,
                run_id="pending-run-id",
                route_id=None,
                opportunity_id="opp-mfg-lfp-cell-acc",
                source_id="src-mfg-pli-acc-01",
                finding_ids=["find-mfg-cell-acc-04"],
                claim_type="estimate",
                confidence_score=0.70,
                assumptions=["Upstream Li2CO3/FePO4/LFP CAM ramp offsets bare cell import share"],
                last_verified_at=now,
                is_illustrative=True,
            ),
            MaterialMarketLinkSchema(
                link_id="link-mfg-07-export-cam",
                corridor_id=CORRIDOR_MFG_BATTERY,
                from_entity_id="ent-mfg-lfp-cam",
                to_entity_id="ent-mkt-export-global",
                relationship_type="targets_market",
                stage_order=12,
                stage_label="Non-FEOC LFP CAM export pathway to EU / US supply chains",
                agent_id=AGENT_ID,
                run_id="pending-run-id",
                route_id="route-mfg-lfp-cam",
                opportunity_id="opp-mfg-lfp-cam-powder",
                source_id="src-mfg-cathode-spec-02",
                finding_ids=["find-mfg-lfp-cam-03"],
                claim_type="analyst_judgement",
                confidence_score=0.58,
                assumptions=["Passes 12–18 month international OEM qualification & trace specs"],
                last_verified_at=now,
                is_illustrative=True,
            ),
        ]
    )

    return briefs, opp_details, mfg_routes, findings, links


def evaluate_manufacturing_corridor(
    db: Session,
    run_id: str = "eval-preview",
) -> ManufacturingEvaluationResponse:
    """Evaluate Agent 3 candidates live against persisted Agent 1 trade & Agent 2 recycling DB."""
    from app.services.research_store import ensure_anchor_workspace_seeded

    ensure_anchor_workspace_seeded(db)
    trade_obs = load_trade_observations_from_db(db)
    if not any(o.hs_code == "28369100" for o in trade_obs):
        seed_baseline_trade_snapshot(db, SNAPSHOT_SOURCES, build_snapshot_observations())
        trade_obs = load_trade_observations_from_db(db)

    recycling_routes = load_process_routes_from_db(
        db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
    )
    if not recycling_routes:
        run_advanced_recycling_agent(provider=MockModelProvider(), db=db)
        recycling_routes = load_process_routes_from_db(
            db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
        )

    now = datetime.now(UTC)
    briefs, _opps, _routes, _findings, _links = _build_manufacturing_candidates(
        trade_obs=trade_obs,
        recycling_routes=recycling_routes,
        now=now,
    )
    persisted_routes = load_process_routes_from_db(
        db, agent_id=AGENT_ID, route_category="manufacturing"
    )
    persisted_links = load_material_links_from_db(
        db, corridor_id=CORRIDOR_MFG_BATTERY, agent_id=AGENT_ID
    )
    persisted_findings = load_findings_from_db(db, agent_id=AGENT_ID)
    all_sources = {s.source_id: s for s in load_sources_from_db(db)}
    used_sids = (
        {r.source_id for r in persisted_routes}
        | {lk.source_id for lk in persisted_links}
        | {f.source_id for f in persisted_findings}
        | {e.source_id for b in briefs for e in b.import_dependencies}
    )
    sources = [all_sources[sid] for sid in used_sids if sid in all_sources]

    return ManufacturingEvaluationResponse(
        corridor_id=CORRIDOR_MFG_BATTERY,
        candidates=briefs,
        routes=persisted_routes,
        material_links=persisted_links,
        findings=persisted_findings,
        sources=sources,
    )


def run_manufacturing_opportunity_agent(
    provider: ModelProvider,
    request: ManufacturingRunRequest | None = None,
    db: Session | None = None,
) -> AgentRunRecordSchema:
    """Execute Agent 3 connected to persisted Agent 1 trade & Agent 2 recycling outputs."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    req = request or ManufacturingRunRequest()
    run_id = f"run-mfg-{uuid4().hex[:8]}"

    warnings: list[str] = []
    target_corridors = req.corridors or ["li_ion_cathode_battery"]
    if any(c != "li_ion_cathode_battery" for c in target_corridors):
        deferred = [c for c in target_corridors if c != "li_ion_cathode_battery"]
        warnings.append(
            f"Corridors {deferred} deferred until Li-ion/cathode vertical slice is verified."
        )

    if db is not None:
        from app.services.research_store import ensure_anchor_workspace_seeded

        ensure_anchor_workspace_seeded(db)
        if req.refresh_upstream:
            run_import_intelligence_agent(provider=provider, db=db)
            run_advanced_recycling_agent(provider=provider, db=db)

        trade_obs = load_trade_observations_from_db(db)
        if not any(o.hs_code == "28369100" for o in trade_obs):
            seed_baseline_trade_snapshot(db, SNAPSHOT_SOURCES, build_snapshot_observations())
            trade_obs = load_trade_observations_from_db(db)

        recycling_routes = load_process_routes_from_db(
            db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
        )
        if not recycling_routes:
            run_advanced_recycling_agent(provider=provider, db=db)
            recycling_routes = load_process_routes_from_db(
                db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
            )
    else:
        trade_obs = build_snapshot_observations()
        from app.agents.advanced_recycling import _build_li_ion_process_routes

        recycling_routes = _build_li_ion_process_routes(run_id=run_id, now=started)

    briefs, opp_details, mfg_routes, raw_findings, raw_links = _build_manufacturing_candidates(
        trade_obs=trade_obs,
        recycling_routes=recycling_routes,
        now=started,
    )

    routes = [r.model_copy(update={"run_id": run_id}) for r in mfg_routes]
    findings = [f.model_copy(update={"run_id": run_id}) for f in raw_findings]
    links = [lk.model_copy(update={"run_id": run_id}) for lk in raw_links]

    finished = datetime.now(UTC)
    duration_ms = max(1, int((time.perf_counter() - t0) * 1000))
    audit_id = f"aud-mfg-{uuid4().hex[:8]}"

    audit_event = AuditEventSchema(
        event_id=audit_id,
        entity_type="agent_run",
        entity_id=run_id,
        action="manufacturing_opportunity_completed",
        actor=AGENT_ID,
        detail=(
            f"Evaluated {len(briefs)} priority battery manufacturing candidates consuming "
            "Agent 1/2 inputs; locked to insufficient_evidence until EPC CAPEX/OPEX quotes land."
        ),
        created_at=finished,
    )

    run_record = AgentRunRecordSchema(
        run_id=run_id,
        agent_id=AGENT_ID,
        agent_name=AGENT_NAME,
        charter_summary=AGENT_CHARTER,
        status="completed",
        started_at=started,
        finished_at=finished,
        duration_ms=duration_ms,
        provider_used=provider.health_check().provider,
        source_mode="curated_manufacturing_corpus",
        observations_ingested=len(briefs),
        findings_emitted=len(findings),
        warnings=warnings,
        audit_event_id=audit_id,
        is_illustrative=all(b.is_illustrative for b in briefs),
    )

    if db is not None:
        from app.agents.advanced_recycling import RECYCLING_ENTITIES

        # Ensure upstream canonical entities referenced as from_entity_id exist cleanly
        all_entities = [*RECYCLING_ENTITIES, *MANUFACTURING_ENTITIES]
        finding_opp_map = {
            f.finding_id: opp.opportunity_id
            for f, opp in zip(findings, opp_details, strict=True)
        }
        persist_graph_agent_batch(
            db=db,
            sources=list(MANUFACTURING_SOURCES),
            entities=all_entities,
            routes=routes,
            links=links,
            findings=findings,
            run_record=run_record,
            audit_event=audit_event,
            finding_opportunity_map=finding_opp_map,
            opportunities=opp_details,
        )

    return run_record


def get_manufacturing_agent_runs(db: Session) -> list[AgentRunRecordSchema]:
    """Return Agent 3 execution runs ordered newest first."""
    return load_agent_runs_from_db(db, agent_id=AGENT_ID)


def get_manufacturing_entities_from_db(db: Session) -> list[CanonicalEntitySchema]:
    """Return canonical entities linked to Agent 3 manufacturing routes & links."""
    links = load_material_links_from_db(db, corridor_id=CORRIDOR_LI_ION_LFP)
    ids = {lk.from_entity_id for lk in links} | {lk.to_entity_id for lk in links}
    return load_entities_from_db(db, entity_ids=ids or None)
