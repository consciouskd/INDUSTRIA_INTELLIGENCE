"""Illustrative Phase 0 anchor fixtures centered on the v1.1 Li-ion and Solar corridors."""

from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.models.entities import (
    AuditEventORM,
    CanonicalEntityORM,
    EntityAliasORM,
    EvidenceFindingORM,
    FinancialScenarioORM,
    OpportunityORM,
    OpportunityScoreORM,
    ProcessRouteORM,
    SourceRecordORM,
    TradeObservationORM,
)
from app.schemas.domain import (
    AuditEventSchema,
    CanonicalEntitySchema,
    EvidenceFindingSchema,
    FinancialLayerMetrics,
    FinancialScenarioSchema,
    OpportunityDetailSchema,
    OpportunitySummarySchema,
    ProcessRouteSchema,
    ProcessStageSchema,
    SourceRecordSchema,
    TradeObservationSchema,
)
from app.services.scoring import DimensionInput, evaluate_opportunity_score
from app.services.validation import compute_freshness_state, detect_claim_conflicts

FIXTURE_TIMESTAMP = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)

ANCHOR_ENTITIES: list[CanonicalEntitySchema] = [
    CanonicalEntitySchema(
        entity_id="ent-hs-85076000",
        entity_type="hs_code",
        canonical_name="Lithium-ion accumulators",
        canonical_code="85076000",
        aliases=["8507.60", "Li-ion cells", "Lithium-ion batteries"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mat-black-mass",
        entity_type="material",
        canonical_name="Battery Black Mass",
        canonical_code="MAT-BLACK-MASS",
        aliases=["black mass", "shredded Li-ion electrode powder", "spent CAM powder"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mat-lfp",
        entity_type="material",
        canonical_name="Lithium Iron Phosphate",
        canonical_code="MAT-LFP",
        aliases=["LFP", "LiFePO4", "LFP cathode powder"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-pol-bwmr-2022",
        entity_type="policy_instrument",
        canonical_name="Battery Waste Management Rules (EPR)",
        canonical_code="IN-MOEFCC-BWMR-2022",
        aliases=["BWMR 2022", "Battery EPR India"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mat-pv-waste",
        entity_type="material",
        canonical_name="End-of-Life Solar PV Module",
        canonical_code="MAT-EOL-PV",
        aliases=["c-Si solar waste", "EOL PV panels", "solar module scrap"],
    ),
]

ANCHOR_SOURCES: list[SourceRecordSchema] = [
    SourceRecordSchema(
        source_id="src-demo-trade-01",
        canonical_url="https://example.invalid/illustrative/commerce-hs8507-fy26",
        title="[ILLUSTRATIVE FIXTURE] India HS 8507/2825 Import Exposure Summary",
        publisher="Illustrative Phase 0 Fixture (DGCI&S Schema Placeholder)",
        source_type="official_trade_placeholder",
        cadence="monthly",
        publication_date=date(2026, 10, 15),
        retrieved_at=FIXTURE_TIMESTAMP,
        content_hash="sha256:illustrative_trade_01",
        license_notes="Synthetic Phase 0 development fixture; replace with DGCI&S/Comtrade feed.",
        quality_tier="primary_official",
        limitations="Illustrative demo numbers only; not real trade statistics.",
    ),
    SourceRecordSchema(
        source_id="src-demo-bwmr-02",
        canonical_url="https://example.invalid/illustrative/moefcc-bwmr-epr",
        title="[ILLUSTRATIVE FIXTURE] Battery Waste EPR & PLI ACC Policy Brief",
        publisher="Illustrative Phase 0 Fixture (Policy Placeholder)",
        source_type="policy_placeholder",
        cadence="weekly",
        publication_date=date(2026, 11, 5),
        retrieved_at=FIXTURE_TIMESTAMP,
        content_hash="sha256:illustrative_policy_02",
        license_notes="Illustrative placeholder pending live CPCB/MoEFCC ingestion.",
        quality_tier="primary_official",
        limitations="Illustrative compliance summary only.",
    ),
    SourceRecordSchema(
        source_id="src-demo-hydromet-03",
        canonical_url="https://example.invalid/illustrative/hydromet-commercial-benchmark",
        title="[ILLUSTRATIVE FIXTURE] Hydrometallurgical Black-Mass Refining Benchmark",
        publisher="Illustrative Phase 0 Fixture (Plant Disclosure Placeholder)",
        source_type="plant_disclosure_placeholder",
        cadence="monthly",
        publication_date=date(2026, 11, 1),
        retrieved_at=FIXTURE_TIMESTAMP,
        content_hash="sha256:illustrative_hydromet_03",
        license_notes="Illustrative demo fixture.",
        quality_tier="industry_filing",
        limitations="Requires Indian commercial plant verification for CAPEX/OPEX.",
    ),
    SourceRecordSchema(
        source_id="src-demo-lfp-study-a",
        canonical_url="https://example.invalid/illustrative/direct-lfp-pilot-a",
        title="[ILLUSTRATIVE FIXTURE] Direct LFP Relithiation Study A",
        publisher="Illustrative Lab Fixture A",
        source_type="research_placeholder",
        cadence="ad_hoc",
        publication_date=date(2026, 9, 10),
        retrieved_at=FIXTURE_TIMESTAMP,
        content_hash="sha256:illustrative_lfp_a",
        license_notes="Illustrative fixture showing conflicting lab results.",
        quality_tier="peer_reviewed",
        limitations="Lab-scale batch data only; synthetic feedstock.",
    ),
    SourceRecordSchema(
        source_id="src-demo-lfp-study-b",
        canonical_url="https://example.invalid/illustrative/direct-lfp-pilot-b",
        title="[ILLUSTRATIVE FIXTURE] Direct LFP Relithiation Study B",
        publisher="Illustrative Lab Fixture B",
        source_type="research_placeholder",
        cadence="ad_hoc",
        publication_date=date(2026, 10, 20),
        retrieved_at=FIXTURE_TIMESTAMP,
        content_hash="sha256:illustrative_lfp_b",
        license_notes="Illustrative fixture showing conflicting lab results.",
        quality_tier="peer_reviewed",
        limitations="Impurity buildup noted after 2nd cycle.",
    ),
    SourceRecordSchema(
        source_id="src-demo-solar-04",
        canonical_url="https://example.invalid/illustrative/solar-pv-recovery-india",
        title="[ILLUSTRATIVE FIXTURE] India End-of-Life Solar PV Recovery Assessment",
        publisher="Illustrative Phase 0 Fixture (MNRE/Industry Placeholder)",
        source_type="industry_placeholder",
        cadence="monthly",
        publication_date=date(2026, 11, 2),
        retrieved_at=FIXTURE_TIMESTAMP,
        content_hash="sha256:illustrative_solar_04",
        license_notes="Illustrative demo fixture.",
        quality_tier="secondary",
        limitations="Illustrative numbers pending live MNRE/Comtrade integration.",
    ),
]


def _build_findings() -> list[EvidenceFindingSchema]:
    base_findings = [
        EvidenceFindingSchema(
            finding_id="find-demo-001",
            agent_id="import_intelligence",
            run_id="run-phase0-fixture",
            title="[DEMO] High China concentration in HS 8507.60 Li-ion cell imports",
            summary="Illustrative placeholder tracking India's reliance on imported Li-ion cells.",
            category="import_dependency",
            geography="India",
            entity_ids=["ent-hs-85076000", "ent-mat-black-mass"],
            claim_type="official_statistic",
            claim="Illustrative China share of India HS 8507.60 imports shown as 76%.",
            value=76.0,
            unit="%_import_share",
            period="FY26-H1",
            event_date=date(2026, 9, 30),
            source_id="src-demo-trade-01",
            source_url="https://example.invalid/illustrative/commerce-hs8507-fy26",
            source_title="[ILLUSTRATIVE FIXTURE] India HS 8507/2825 Import Exposure Summary",
            publisher="Illustrative Phase 0 Fixture (DGCI&S Schema Placeholder)",
            publication_date=date(2026, 10, 15),
            retrieved_at=FIXTURE_TIMESTAMP,
            evidence_excerpt_or_location="Table 1 (illustrative fixture)",
            source_quality="Illustrative placeholder (awaiting live DGCI&S/Comtrade ingestion)",
            confidence_score=0.85,
            confidence_rationale="Schema demonstration fixture with complete provenance fields.",
            limitations="Synthetic placeholder; must be replaced by verified Phase 2 trade feed.",
            next_validation_step="Connect UN Comtrade / DGCI&S feed for HS 8507.60 in Phase 2.",
            status="needs_validation",
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-demo-002",
            agent_id="policy_regulatory",
            run_id="run-phase0-fixture",
            title="[DEMO] Battery Waste Management Rules EPR recycling mandates",
            summary="Illustrative policy anchor noting phased EPR recovery obligations.",
            category="policy_mandate",
            geography="India",
            entity_ids=["ent-pol-bwmr-2022", "ent-mat-black-mass"],
            claim_type="official_statistic",
            claim="Illustrative EPR obligation supports domestic black-mass recovery demand.",
            value="Mandated EPR targets",
            unit="policy_rule",
            period="2026-2031",
            event_date=date(2026, 4, 1),
            source_id="src-demo-bwmr-02",
            source_url="https://example.invalid/illustrative/moefcc-bwmr-epr",
            source_title="[ILLUSTRATIVE FIXTURE] Battery Waste EPR & PLI ACC Policy Brief",
            publisher="Illustrative Phase 0 Fixture (Policy Placeholder)",
            publication_date=date(2026, 11, 5),
            retrieved_at=FIXTURE_TIMESTAMP,
            evidence_excerpt_or_location="Section 2 (illustrative fixture)",
            source_quality="Illustrative placeholder",
            confidence_score=0.80,
            confidence_rationale="Structured policy fixture ready for CPCB portal verification.",
            limitations="Requires verification of latest CPCB EPR certificate floor prices.",
            next_validation_step="Verify active MoEFCC/CPCB amendments in Phase 5.",
            status="needs_validation",
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-demo-003",
            agent_id="advanced_recycling",
            run_id="run-phase0-fixture",
            title="[DEMO] Commercial hydrometallurgical Co/Ni/Li recovery benchmark",
            summary="Illustrative commercial-scale hydromet benchmark with unknown Indian CAPEX.",
            category="process_yield",
            geography="India / Global Benchmark",
            entity_ids=["ent-mat-black-mass"],
            claim_type="company_claim",
            claim=(
                "Illustrative lithium carbonate recovery benchmark of 91% from sorted black mass."
            ),
            value=91.0,
            unit="%_li_recovery",
            period="2026",
            event_date=date(2026, 10, 1),
            source_id="src-demo-hydromet-03",
            source_url="https://example.invalid/illustrative/hydromet-commercial-benchmark",
            source_title="[ILLUSTRATIVE FIXTURE] Hydrometallurgical Black-Mass Refining Benchmark",
            publisher="Illustrative Phase 0 Fixture (Plant Disclosure Placeholder)",
            publication_date=date(2026, 11, 1),
            retrieved_at=FIXTURE_TIMESTAMP,
            evidence_excerpt_or_location="Mass Balance Table (illustrative fixture)",
            source_quality="Illustrative commercial-scale benchmark placeholder",
            confidence_score=0.72,
            confidence_rationale="Feedstock impurity boundary documented; Indian CAPEX unknown.",
            limitations="Commercial CAPEX and reagent price in India not yet benchmarked.",
            next_validation_step="Collect EPC quotes and GIDC/MIDC reagent/effluent benchmarks.",
            status="needs_validation",
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-demo-004",
            agent_id="advanced_recycling",
            run_id="run-phase0-fixture",
            title="[DEMO] Direct LFP relithiation lithium recovery claim (Study A)",
            summary="Illustrative lab study reporting high direct LFP regeneration recovery.",
            category="direct_lfp_recovery",
            geography="Global Lab",
            entity_ids=["ent-mat-lfp"],
            claim_type="research_result",
            claim="Illustrative lab study A reports 88% lithium recovery via direct relithiation.",
            value=88.0,
            unit="%_li_recovery",
            period="2026",
            event_date=date(2026, 8, 15),
            source_id="src-demo-lfp-study-a",
            source_url="https://example.invalid/illustrative/direct-lfp-pilot-a",
            source_title="[ILLUSTRATIVE FIXTURE] Direct LFP Relithiation Study A",
            publisher="Illustrative Lab Fixture A",
            publication_date=date(2026, 9, 10),
            retrieved_at=FIXTURE_TIMESTAMP,
            evidence_excerpt_or_location="Table 2 (illustrative fixture)",
            source_quality="Lab-scale fixture (single-source synthetic scrap)",
            confidence_score=0.45,
            confidence_rationale="Lab-only result; conflicts with Study B.",
            limitations="Tested on clean factory cathode scrap, not mixed end-of-life cells.",
            next_validation_step="Reconcile against mixed-scrap pilot trials.",
            status="needs_validation",
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-demo-005",
            agent_id="advanced_recycling",
            run_id="run-phase0-fixture",
            title="[DEMO] Direct LFP relithiation lithium recovery claim (Study B)",
            summary=(
                "Illustrative lab study reporting lower recovery due to aluminium/copper fouling."
            ),
            category="direct_lfp_recovery",
            geography="Global Lab",
            entity_ids=["ent-mat-lfp"],
            claim_type="research_result",
            claim="Illustrative lab study B reports 74% lithium recovery on end-of-life LFP cells.",
            value=74.0,
            unit="%_li_recovery",
            period="2026",
            event_date=date(2026, 9, 25),
            source_id="src-demo-lfp-study-b",
            source_url="https://example.invalid/illustrative/direct-lfp-pilot-b",
            source_title="[ILLUSTRATIVE FIXTURE] Direct LFP Relithiation Study B",
            publisher="Illustrative Lab Fixture B",
            publication_date=date(2026, 10, 20),
            retrieved_at=FIXTURE_TIMESTAMP,
            evidence_excerpt_or_location="Section 4.1 (illustrative fixture)",
            source_quality="Lab-scale fixture (EOL feedstock)",
            confidence_score=0.50,
            confidence_rationale="Highlights real-world impurity degradation vs. Study A.",
            limitations="No continuous pilot data available yet.",
            next_validation_step="Require TRL 5–6 pilot mass balance before scoring.",
            status="needs_validation",
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-demo-006",
            agent_id="manufacturing_opportunity",
            run_id="run-phase0-fixture",
            title="[DEMO] Solar PV EOL silver and low-iron glass recovery opportunity",
            summary="Illustrative secondary corridor for domestic PV module recycling.",
            category="pv_recycling_demand",
            geography="India",
            entity_ids=["ent-mat-pv-waste"],
            claim_type="estimate",
            claim="Illustrative PV waste stream supports regional mechanical-chemical recovery.",
            value=85.0,
            unit="%_glass_mass_recovery",
            period="2026",
            event_date=date(2026, 10, 10),
            source_id="src-demo-solar-04",
            source_url="https://example.invalid/illustrative/solar-pv-recovery-india",
            source_title="[ILLUSTRATIVE FIXTURE] India End-of-Life Solar PV Recovery Assessment",
            publisher="Illustrative Phase 0 Fixture (MNRE/Industry Placeholder)",
            publication_date=date(2026, 11, 2),
            retrieved_at=FIXTURE_TIMESTAMP,
            evidence_excerpt_or_location="Executive Summary (illustrative fixture)",
            source_quality="Illustrative industry estimate placeholder",
            confidence_score=0.68,
            confidence_rationale="Demonstrates multi-corridor comparison in Phase 0.",
            limitations="Requires state-wise PV waste collection logistics verification.",
            next_validation_step="Map Gujarat/Rajasthan utility-scale repowering waste volumes.",
            status="needs_validation",
            is_illustrative=True,
        ),
    ]

    detected_conflicts = detect_claim_conflicts(base_findings)
    source_cadence = {src.source_id: src.cadence for src in ANCHOR_SOURCES}
    hydrated: list[EvidenceFindingSchema] = []
    for item in base_findings:
        freshness = compute_freshness_state(
            item.retrieved_at,
            source_cadence.get(item.source_id, "monthly"),
            now=FIXTURE_TIMESTAMP,
        )
        hydrated.append(
            item.model_copy(
                update={
                    "conflicts": detected_conflicts.get(item.finding_id, []),
                    "freshness": freshness,
                }
            )
        )
    return hydrated


ANCHOR_FINDINGS: list[EvidenceFindingSchema] = _build_findings()

ANCHOR_TRADE_OBSERVATIONS: list[TradeObservationSchema] = [
    TradeObservationSchema(
        observation_id="trd-demo-8507-chn",
        hs_code="85076000",
        hs_revision="HS 2022",
        commodity_name="[DEMO] Lithium-ion accumulators",
        period="FY26-H1",
        origin_country="China",
        is_china=True,
        import_value_usd=1820000000.0,
        import_value_inr_crore=15288.0,
        quantity=None,
        quantity_unit="unknown_mixed_units",
        china_share_pct=76.0,
        yoy_growth_pct=21.4,
        policy_levers=["PLI ACC", "Battery Waste Management Rules (EPR)", "BCD 20% (cells/packs)"],
        source_id="src-demo-trade-01",
        publication_date=date(2026, 10, 15),
        retrieved_at=FIXTURE_TIMESTAMP,
        is_illustrative=True,
    ),
    TradeObservationSchema(
        observation_id="trd-demo-8507-world",
        hs_code="85076000",
        hs_revision="HS 2022",
        commodity_name="[DEMO] Lithium-ion accumulators",
        period="FY26-H1",
        origin_country="World (Total)",
        is_china=False,
        import_value_usd=2395000000.0,
        import_value_inr_crore=20118.0,
        quantity=None,
        quantity_unit="unknown_mixed_units",
        china_share_pct=76.0,
        yoy_growth_pct=18.2,
        policy_levers=["PLI ACC", "Battery Waste Management Rules (EPR)"],
        source_id="src-demo-trade-01",
        publication_date=date(2026, 10, 15),
        retrieved_at=FIXTURE_TIMESTAMP,
        is_illustrative=True,
    ),
]

ANCHOR_PROCESS_ROUTES: list[ProcessRouteSchema] = [
    ProcessRouteSchema(
        route_id="route-demo-hydromet",
        material_name="Li-ion Black Mass (NMC/LFP Mixed)",
        route_name="[DEMO] Mechanical Shredding + Hydrometallurgical Refining",
        trl_scale="commercial",
        trl_level=8,
        feedstock_basis="Dry sorted black mass (Cu < 2%, Al < 2% post-preprocessing)",
        recovery_definition="Elemental mass in battery-grade salts / elemental mass in black mass",
        source_id="src-demo-hydromet-03",
        is_illustrative=True,
        stages=[
            ProcessStageSchema(
                stage_order=1,
                stage_name="Collection & Discharge",
                description="Reverse logistics and safe brine/electrical discharge of spent packs.",
                unknown_metrics=["collection_cost_inr_per_kg"],
            ),
            ProcessStageSchema(
                stage_order=2,
                stage_name="Dismantling & Mechanical Black-Mass Separation",
                description="Crushing, thermal/solvent binder removal, and sieving.",
                recovery_yield_pct=94.0,
                residue_notes="Cu/Al foils, casing steel, and separator plastics separated.",
                unknown_metrics=["electrolyte_offgas_scrubbing_opex"],
            ),
            ProcessStageSchema(
                stage_order=3,
                stage_name="Acid Leaching & Impurity Removal",
                description="H2SO4 + H2O2 leaching with Fe/Al/Cu precipitation.",
                recovery_yield_pct=96.0,
                unknown_metrics=["reagent_consumption_kg_per_t", "water_m3_per_t"],
            ),
            ProcessStageSchema(
                stage_order=4,
                stage_name="Solvent Extraction & Refining",
                description="Selective recovery of CoSO4, NiSO4, MnSO4, and battery-grade Li2CO3.",
                recovery_yield_pct=91.0,
                purity_pct=99.5,
                residue_notes=(
                    "Sodium sulfate effluent crystallization required for ZLD compliance."
                ),
                unknown_metrics=["zld_capex_inr_crore"],
            ),
        ],
    ),
    ProcessRouteSchema(
        route_id="route-demo-lfp-direct",
        material_name="Spent LFP Cathode",
        route_name="[DEMO] Direct LFP Relithiation (Pilot/Lab)",
        trl_scale="laboratory",
        trl_level=3,
        feedstock_basis="Clean sorted LFP cathode scrap (conflicting EOL tolerance)",
        recovery_definition="Electrochemical capacity restoration & Li mass retention",
        source_id="src-demo-lfp-study-b",
        is_illustrative=True,
        stages=[
            ProcessStageSchema(
                stage_order=1,
                stage_name="Cathode Delamination",
                description="Binder dissolution / thermal separation from Al foil.",
                recovery_yield_pct=74.0,
                unknown_metrics=["solvent_recovery_loss_pct", "energy_kwh_per_t"],
            ),
            ProcessStageSchema(
                stage_order=2,
                stage_name="Hydrothermal Relithiation & Annealing",
                description="LiOH/Li2CO3 replenishment and sintering.",
                unknown_metrics=["cycle_life_retention_1000_cycles", "purity_pct"],
            ),
        ],
    ),
    ProcessRouteSchema(
        route_id="route-demo-solar-pv",
        material_name="End-of-Life c-Si Solar PV Module",
        route_name="[DEMO] Thermal-Mechanical Delamination + Silver Leaching",
        trl_scale="pilot",
        trl_level=6,
        feedstock_basis="Crystalline silicon PV modules (25–30 kg/module)",
        recovery_definition="Recovered cullet glass, silicon wafer fraction, and Ag concentrate",
        source_id="src-demo-solar-04",
        is_illustrative=True,
        stages=[
            ProcessStageSchema(
                stage_order=1,
                stage_name="Frame & Junction Box Removal",
                description="Mechanical separation of Al frame and Cu junction cabling.",
                recovery_yield_pct=98.0,
            ),
            ProcessStageSchema(
                stage_order=2,
                stage_name="EVA Delamination & Glass Recovery",
                description="Hot-knife / thermal delamination separating low-iron solar glass.",
                recovery_yield_pct=85.0,
                unknown_metrics=["thermal_energy_kwh_per_t"],
            ),
        ],
    ),
]


def build_anchor_opportunities() -> list[OpportunityDetailSchema]:
    """Build cohesive illustrative OpportunityDetail records for Phase 0."""
    sources_map = {src.source_id: src for src in ANCHOR_SOURCES}
    findings_map = {f.finding_id: f for f in ANCHOR_FINDINGS}

    opp1_score = evaluate_opportunity_score(
        dimension_inputs=[
            DimensionInput(
                "market_demand_growth", 82.0, ["find-demo-001"], "[DEMO] Strong EV/BESS demand."
            ),
            DimensionInput(
                "profitability_potential",
                66.0,
                ["find-demo-003"],
                "[DEMO] Benchmark positive; Indian CAPEX unknown.",
            ),
            DimensionInput(
                "technology_advantage",
                75.0,
                ["find-demo-003"],
                "[DEMO] Proven commercial hydromet route.",
            ),
            DimensionInput(
                "import_substitution_potential",
                88.0,
                ["find-demo-001"],
                "[DEMO] 76% China dependency on HS 8507.",
            ),
            DimensionInput(
                "environmental_impact",
                84.0,
                ["find-demo-002"],
                "[DEMO] Critical mineral circularity; ZLD required.",
            ),
            DimensionInput(
                "manufacturing_feasibility",
                70.0,
                ["find-demo-003"],
                "[DEMO] Reagent & CPCB consent gating.",
            ),
            DimensionInput(
                "export_potential", None, [], "Export parity unverified; treated as unknown."
            ),
            DimensionInput("capital_efficiency", None, [], "Indian EPC CAPEX quote required."),
            DimensionInput(
                "government_support",
                85.0,
                ["find-demo-002"],
                "[DEMO] BWMR EPR + PLI ACC tailwinds.",
            ),
        ],
        finding_confidences=[0.85, 0.80, 0.72],
        trl_scale="commercial",
        has_pilot_validation=True,
        calculated_at=FIXTURE_TIMESTAMP,
    )

    opp1 = OpportunityDetailSchema(
        opportunity_id="opp-li-blackmass-hydromet",
        title="[DEMO] Li-ion Black Mass Hydrometallurgical Recycling & Precursor Recovery",
        sector="Advanced Recycling & Critical Minerals",
        corridor="Li-ion / LFP Battery Value Chain",
        problem_statement=(
            "India imports most lithium-ion cells and refined battery chemicals from China while "
            "domestic black-mass feedstock is increasingly exported before refining."
        ),
        summary=(
            "Illustrative Phase 0 anchor corridor evaluating commercial hydrometallurgical "
            "recovery of battery-grade lithium, cobalt, and nickel salts in India."
        ),
        primary_hs_codes=["85076000"],
        trl_scale="commercial",
        needs_human_review=True,
        unknowns=[
            "Indian EPC plant CAPEX (INR Crore) including Zero Liquid Discharge (ZLD) unit",
            "Verified domestic black-mass gate price and Co/Ni/Li metal content variance",
            "State industrial power & hazardous effluent disposal tariff (GIDC/MIDC/SIPCOT)",
        ],
        validation_checklist=[
            "Replace illustrative HS 8507 figures with verified UN Comtrade / DGCI&S feed",
            "Verify CPCB EPR certificate floor pricing and black-mass export restrictions",
            "Collect 2+ Indian EPC CAPEX/OPEX quotes before unlocking Feasibility Lab IRR",
        ],
        score=opp1_score,
        sources=[
            sources_map["src-demo-trade-01"],
            sources_map["src-demo-bwmr-02"],
            sources_map["src-demo-hydromet-03"],
        ],
        findings=[
            findings_map["find-demo-001"],
            findings_map["find-demo-002"],
            findings_map["find-demo-003"],
        ],
        trade_observations=ANCHOR_TRADE_OBSERVATIONS,
        process_routes=[ANCHOR_PROCESS_ROUTES[0]],
        financial_scenarios=[
            FinancialScenarioSchema(
                scenario_id="fin-demo-hydromet-base",
                scenario_name="Phase 0 Baseline (Unmeasured Economics Marked Unknown)",
                currency_basis="Constant FY26 INR",
                horizon_years=10,
                sourced_benchmarks=FinancialLayerMetrics(usd_inr_rate=84.0),
                user_inputs=FinancialLayerMetrics(power_tariff_inr_per_kwh=7.5),
                deterministic_outputs=FinancialLayerMetrics(),
                required_measurements=[
                    "capex_inr_crore",
                    "reagent_opex_inr_per_tonne",
                    "zld_effluent_cost_inr_per_tonne",
                    "feedstock_black_mass_cost_inr_per_tonne",
                ],
                is_illustrative=True,
            )
        ],
        audit_events=[
            AuditEventSchema(
                event_id="aud-demo-001",
                entity_type="opportunity",
                entity_id="opp-li-blackmass-hydromet",
                action="fixture_seeded",
                actor="phase0_seed",
                detail=(
                    "Seeded illustrative anchor opportunity; "
                    "economics intentionally marked unknown."
                ),
                created_at=FIXTURE_TIMESTAMP,
            )
        ],
        is_illustrative=True,
    )

    opp2_score = evaluate_opportunity_score(
        dimension_inputs=[
            DimensionInput(
                "market_demand_growth", 78.0, ["find-demo-001"], "[DEMO] Rising LFP EV adoption."
            ),
            DimensionInput(
                "profitability_potential", None, [], "Unknown: no pilot OPEX or yield convergence."
            ),
            DimensionInput(
                "technology_advantage",
                None,
                [],
                "Blocked by conflicting lab yield claims (88% vs 74%).",
            ),
            DimensionInput(
                "import_substitution_potential",
                80.0,
                ["find-demo-001"],
                "[DEMO] High LFP import reliance.",
            ),
            DimensionInput(
                "environmental_impact",
                88.0,
                ["find-demo-004"],
                "[DEMO] Lower acid use if direct route works.",
            ),
            DimensionInput("manufacturing_feasibility", None, [], "Unknown at commercial scale."),
            DimensionInput("export_potential", None, [], "Unknown."),
            DimensionInput("capital_efficiency", None, [], "Unknown."),
            DimensionInput("government_support", 75.0, ["find-demo-002"], "[DEMO] EPR aligned."),
        ],
        finding_confidences=[0.45, 0.50],
        trl_scale="laboratory",
        has_pilot_validation=False,
        calculated_at=FIXTURE_TIMESTAMP,
    )

    opp2 = OpportunityDetailSchema(
        opportunity_id="opp-lfp-direct-cathode",
        title="[DEMO] Direct LFP Cathode Regeneration (Pilot/Lab Gate Example)",
        sector="Advanced Recycling & Cathode Materials",
        corridor="Li-ion / LFP Battery Value Chain",
        problem_statement=(
            "Standard hydrometallurgy struggles economically on low-cobalt LFP chemistry, "
            "motivating direct cathode relithiation—but lab claims conflict and commercial "
            "viability is unproven."
        ),
        summary=(
            "Illustrative Phase 0 example demonstrating conflicting lab findings and automatic "
            "`insufficient_evidence` gating."
        ),
        primary_hs_codes=["85076000"],
        trl_scale="laboratory",
        needs_human_review=True,
        unknowns=[
            "Resolution of conflicting recovery claims (88% synthetic scrap vs. 74% EOL cells)",
            "Electrochemical cycle-life qualification with Indian cell OEMs",
            "Continuous pilot CAPEX, OPEX, and impurity tolerance limits",
        ],
        validation_checklist=[
            "Do not promote until TRL 5–6 continuous pilot data reconciles Study A vs. Study B",
        ],
        score=opp2_score,
        sources=[sources_map["src-demo-lfp-study-a"], sources_map["src-demo-lfp-study-b"]],
        findings=[findings_map["find-demo-004"], findings_map["find-demo-005"]],
        trade_observations=[],
        process_routes=[ANCHOR_PROCESS_ROUTES[1]],
        financial_scenarios=[],
        audit_events=[
            AuditEventSchema(
                event_id="aud-demo-002",
                entity_type="opportunity",
                entity_id="opp-lfp-direct-cathode",
                action="evidence_gate_locked",
                actor="scoring_engine_v1.0",
                detail=(
                    "Locked to insufficient_evidence "
                    "(>=2 core dimensions missing + lab_only_trl_without_pilot)."
                ),
                created_at=FIXTURE_TIMESTAMP,
            )
        ],
        is_illustrative=True,
    )

    opp3_score = evaluate_opportunity_score(
        dimension_inputs=[
            DimensionInput(
                "market_demand_growth",
                74.0,
                ["find-demo-006"],
                "[DEMO] Growing solar repowering stream.",
            ),
            DimensionInput(
                "profitability_potential",
                58.0,
                ["find-demo-006"],
                "[DEMO] Dependent on silver & glass gate fee.",
            ),
            DimensionInput(
                "technology_advantage",
                65.0,
                ["find-demo-006"],
                "[DEMO] Mechanical-thermal delamination at pilot scale.",
            ),
            DimensionInput(
                "import_substitution_potential",
                72.0,
                ["find-demo-006"],
                "[DEMO] Low-iron solar glass import offset.",
            ),
            DimensionInput(
                "environmental_impact",
                86.0,
                ["find-demo-006"],
                "[DEMO] Diverts lead/cadmium/glass from landfill.",
            ),
            DimensionInput(
                "manufacturing_feasibility",
                62.0,
                ["find-demo-006"],
                "[DEMO] Regional logistics dispersion challenge.",
            ),
            DimensionInput("export_potential", None, [], "Unknown."),
            DimensionInput(
                "capital_efficiency", 60.0, ["find-demo-006"], "[DEMO] Modular line potential."
            ),
            DimensionInput(
                "government_support",
                70.0,
                ["find-demo-006"],
                "[DEMO] E-waste solar PV rules inclusion.",
            ),
        ],
        finding_confidences=[0.68],
        trl_scale="pilot",
        has_pilot_validation=True,
        calculated_at=FIXTURE_TIMESTAMP,
    )

    opp3 = OpportunityDetailSchema(
        opportunity_id="opp-solar-pv-recovery",
        title="[DEMO] End-of-Life Solar PV Module Glass, Silicon & Silver Recovery",
        sector="Green Energy & Circular Economy",
        corridor="Solar PV Recovery & Domestic Glass Value Chain",
        problem_statement=(
            "India's rapid utility-scale solar deployment will generate concentrated regional PV "
            "waste while domestic solar glass and silver paste rely heavily on imports."
        ),
        summary=(
            "Illustrative secondary anchor corridor enabling side-by-side "
            "Opportunity Explorer comparisons."
        ),
        primary_hs_codes=["85414300"],
        trl_scale="pilot",
        needs_human_review=True,
        unknowns=[
            "State-level utility repowering collection density",
            "Recovered solar glass cullet iron-ppm qualification",
        ],
        validation_checklist=["Verify E-Waste Management Rules solar PV collection targets"],
        score=opp3_score,
        sources=[sources_map["src-demo-solar-04"]],
        findings=[findings_map["find-demo-006"]],
        trade_observations=[],
        process_routes=[ANCHOR_PROCESS_ROUTES[2]],
        financial_scenarios=[],
        audit_events=[
            AuditEventSchema(
                event_id="aud-demo-003",
                entity_type="opportunity",
                entity_id="opp-solar-pv-recovery",
                action="fixture_seeded",
                actor="phase0_seed",
                detail="Seeded secondary Solar PV illustrative corridor.",
                created_at=FIXTURE_TIMESTAMP,
            )
        ],
        is_illustrative=True,
    )

    return [opp1, opp2, opp3]


ANCHOR_OPPORTUNITIES: list[OpportunityDetailSchema] = build_anchor_opportunities()


def to_opportunity_summary(detail: OpportunityDetailSchema) -> OpportunitySummarySchema:
    """Project full opportunity detail into compact list summary."""
    return OpportunitySummarySchema(
        opportunity_id=detail.opportunity_id,
        title=detail.title,
        sector=detail.sector,
        corridor=detail.corridor,
        summary=detail.summary,
        primary_hs_codes=detail.primary_hs_codes,
        trl_scale=detail.trl_scale,
        score_status=detail.score.status,
        attractiveness_score=detail.score.attractiveness_score,
        confidence_score=detail.score.confidence_score,
        blocking_risk_flags=detail.score.blocking_risk_flags,
        needs_human_review=detail.needs_human_review,
        is_illustrative=detail.is_illustrative,
    )


def seed_anchor_fixtures(db: Session) -> None:
    """Idempotently persist illustrative Phase 0 anchor records into the database."""
    for src in ANCHOR_SOURCES:
        db.merge(
            SourceRecordORM(
                source_id=src.source_id,
                canonical_url=src.canonical_url,
                title=src.title,
                publisher=src.publisher,
                source_type=src.source_type,
                cadence=src.cadence,
                publication_date=src.publication_date,
                retrieved_at=src.retrieved_at,
                content_hash=src.content_hash,
                license_notes=src.license_notes,
                quality_tier=src.quality_tier,
                limitations=src.limitations,
            )
        )

    for ent in ANCHOR_ENTITIES:
        db.merge(
            CanonicalEntityORM(
                entity_id=ent.entity_id,
                entity_type=ent.entity_type,
                canonical_name=ent.canonical_name,
                canonical_code=ent.canonical_code,
                metadata_json={},
            )
        )
        for alias in ent.aliases:
            existing = db.query(EntityAliasORM).filter_by(alias_text=alias).first()
            if existing is None:
                db.add(EntityAliasORM(entity_id=ent.entity_id, alias_text=alias))

    db.flush()

    for opp in ANCHOR_OPPORTUNITIES:
        db.merge(
            OpportunityORM(
                opportunity_id=opp.opportunity_id,
                title=opp.title,
                sector=opp.sector,
                corridor=opp.corridor,
                problem_statement=opp.problem_statement,
                summary=opp.summary,
                primary_hs_codes_json=opp.primary_hs_codes,
                trl_scale=opp.trl_scale,
                needs_human_review=opp.needs_human_review,
                unknowns_json=opp.unknowns,
                validation_checklist_json=opp.validation_checklist,
                is_illustrative=opp.is_illustrative,
            )
        )
        db.flush()
        db.merge(
            OpportunityScoreORM(
                score_id=f"score-{opp.opportunity_id}",
                opportunity_id=opp.opportunity_id,
                score_model_version=opp.score.score_model_version,
                calculated_at=opp.score.calculated_at,
                status=opp.score.status,
                attractiveness_score=opp.score.attractiveness_score,
                confidence_score=opp.score.confidence_score,
                missing_core_dimensions=opp.score.missing_core_dimensions,
                missing_total_dimensions=opp.score.missing_total_dimensions,
                blocking_risk_flags_json=opp.score.blocking_risk_flags,
                dimensions_json=[d.model_dump() for d in opp.score.dimensions],
            )
        )
        for finding in opp.findings:
            db.merge(
                EvidenceFindingORM(
                    finding_id=finding.finding_id,
                    agent_id=finding.agent_id,
                    run_id=finding.run_id,
                    opportunity_id=opp.opportunity_id,
                    title=finding.title,
                    summary=finding.summary,
                    category=finding.category,
                    geography=finding.geography,
                    entity_ids=finding.entity_ids,
                    claim_type=finding.claim_type,
                    claim=finding.claim,
                    value_text=str(finding.value) if finding.value is not None else None,
                    unit=finding.unit,
                    period=finding.period,
                    event_date=finding.event_date,
                    source_id=finding.source_id,
                    evidence_excerpt_or_location=finding.evidence_excerpt_or_location,
                    source_quality=finding.source_quality,
                    confidence_score=finding.confidence_score,
                    confidence_rationale=finding.confidence_rationale,
                    limitations=finding.limitations,
                    conflicts_json=[c.model_dump() for c in finding.conflicts],
                    next_validation_step=finding.next_validation_step,
                    status=finding.status,
                    is_illustrative=finding.is_illustrative,
                )
            )
        for trade in opp.trade_observations:
            existing_trade = (
                db.query(TradeObservationORM)
                .filter_by(
                    hs_code=trade.hs_code,
                    period=trade.period,
                    origin_country=trade.origin_country,
                    is_illustrative=trade.is_illustrative,
                )
                .first()
            )
            if existing_trade is None:
                db.merge(
                    TradeObservationORM(
                        observation_id=trade.observation_id,
                        opportunity_id=opp.opportunity_id,
                        hs_code=trade.hs_code,
                        hs_revision=trade.hs_revision,
                        commodity_name=trade.commodity_name,
                        period=trade.period,
                        origin_country=trade.origin_country,
                        is_china=trade.is_china,
                        import_value_usd=trade.import_value_usd,
                        import_value_inr_crore=trade.import_value_inr_crore,
                        quantity=trade.quantity,
                        quantity_unit=trade.quantity_unit,
                        china_share_pct=trade.china_share_pct,
                        yoy_growth_pct=trade.yoy_growth_pct,
                        policy_levers_json=trade.policy_levers,
                        source_id=trade.source_id,
                        publication_date=trade.publication_date,
                        retrieved_at=trade.retrieved_at,
                        is_illustrative=trade.is_illustrative,
                    )
                )
            else:
                if existing_trade.opportunity_id is None:
                    existing_trade.opportunity_id = opp.opportunity_id
                if existing_trade.publication_date is None and trade.publication_date is not None:
                    existing_trade.publication_date = trade.publication_date
                if existing_trade.retrieved_at is None and trade.retrieved_at is not None:
                    existing_trade.retrieved_at = trade.retrieved_at
        for route in opp.process_routes:
            db.merge(
                ProcessRouteORM(
                    route_id=route.route_id,
                    opportunity_id=opp.opportunity_id,
                    material_name=route.material_name,
                    route_name=route.route_name,
                    trl_scale=route.trl_scale,
                    trl_level=route.trl_level,
                    feedstock_basis=route.feedstock_basis,
                    recovery_definition=route.recovery_definition,
                    stages_json=[s.model_dump() for s in route.stages],
                    source_id=route.source_id,
                    is_illustrative=route.is_illustrative,
                )
            )
        for fin in opp.financial_scenarios:
            db.merge(
                FinancialScenarioORM(
                    scenario_id=fin.scenario_id,
                    opportunity_id=opp.opportunity_id,
                    scenario_name=fin.scenario_name,
                    currency_basis=fin.currency_basis,
                    horizon_years=fin.horizon_years,
                    sourced_benchmarks_json=fin.sourced_benchmarks.model_dump(),
                    user_inputs_json=fin.user_inputs.model_dump(),
                    deterministic_outputs_json=fin.deterministic_outputs.model_dump(),
                    required_measurements_json=fin.required_measurements,
                    is_illustrative=fin.is_illustrative,
                )
            )
        for event in opp.audit_events:
            db.merge(
                AuditEventORM(
                    event_id=event.event_id,
                    entity_type=event.entity_type,
                    entity_id=event.entity_id,
                    action=event.action,
                    actor=event.actor,
                    detail=event.detail,
                    created_at=event.created_at,
                )
            )

    db.commit()
