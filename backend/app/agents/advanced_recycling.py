"""Runtime Agent 2: Advanced Recycling Intelligence (Li-ion/LFP priority corridor)."""

import time
from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.connectors.literature_scout import scout_openalex_works
from app.core.config import get_settings
from app.providers.base import ModelProvider
from app.schemas.domain import (
    AdvancedRecyclingRunRequest,
    AgentRunRecordSchema,
    AuditEventSchema,
    CanonicalEntitySchema,
    EvidenceFindingSchema,
    MaterialMarketLinkSchema,
    ProcessRouteSchema,
    ProcessStageSchema,
    RecyclingRouteComparisonResponse,
    SourceRecordSchema,
)
from app.services.agent_store import (
    load_entities_from_db,
    load_material_links_from_db,
    load_process_routes_from_db,
    persist_graph_agent_batch,
)
from app.services.trade_store import (
    load_agent_runs_from_db,
    load_findings_from_db,
    load_sources_from_db,
)
from app.services.validation import compute_freshness_state, detect_claim_conflicts

AGENT_ID = "advanced_recycling"
AGENT_NAME = "Advanced Recycling Intelligence"
AGENT_CHARTER = (
    "Evaluate Indian waste feedstock, collection channels, separation/recovery technologies, "
    "TRL maturity (separating laboratory, pilot, demonstration, and commercial evidence), "
    "mass-balance boundaries, utilities/reagents, and EPR regulatory readiness without "
    "fabricating yields or economics."
)
CADENCE = "weekly"
CORRIDOR_LI_ION_LFP = "corridor-li-ion-lfp"

BASELINE_TIMESTAMP = datetime(2026, 11, 25, 10, 0, tzinfo=UTC)

RECYCLING_ENTITIES: list[CanonicalEntitySchema] = [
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
        entity_id="ent-proc-li-hydromet",
        entity_type="process_route",
        canonical_name="Mechanical + Hydrometallurgical Leaching & Salt Crystallisation",
        canonical_code="PROC-LI-HYDROMET",
        aliases=["hydromet black mass", "acid leaching Li recovery"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-proc-lfp-direct",
        entity_type="process_route",
        canonical_name="Direct LFP Cathode Relithiation / Regeneration",
        canonical_code="PROC-LFP-DIRECT",
        aliases=["direct LFP regeneration", "direct relithiation"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-proc-li-pyromet",
        entity_type="process_route",
        canonical_name="Pyrometallurgical Smelting + Slag Hydrometallurgy",
        canonical_code="PROC-LI-PYROMET",
        aliases=["pyrometallurgical smelting", "smelter black mass"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mat-li2co3",
        entity_type="material",
        canonical_name="Lithium Carbonate (Battery / Technical Grade)",
        canonical_code="MAT-LI2CO3",
        aliases=["Li2CO3", "HS 28369100"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mat-lioh",
        entity_type="material",
        canonical_name="Lithium Hydroxide Monohydrate",
        canonical_code="MAT-LIOH-H2O",
        aliases=["LiOH·H2O", "HS 28252000"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mat-graphite-rec",
        entity_type="material",
        canonical_name="Recovered Anode Graphite",
        canonical_code="MAT-GRAPHITE-REC",
        aliases=["recycled battery graphite"],
    ),
    CanonicalEntitySchema(
        entity_id="ent-mkt-in-cathode",
        entity_type="product",
        canonical_name="Indian Cathode Precursor & Domestic Cell Manufacturing",
        canonical_code="MKT-IN-CAM-PCAM",
        aliases=["Indian CAM/pCAM", "domestic PLI ACC cell makers"],
    ),
]

RECYCLING_SOURCES: list[SourceRecordSchema] = [
    SourceRecordSchema(
        source_id="src-rec-bwmr-cpcb-01",
        canonical_url="https://example.invalid/illustrative/cpcb-bwmr-2022-epr-feedstock",
        title="[CURATED] MoEFCC Battery Waste Management Rules 2022 & Collection Channels",
        publisher="Industria Curated Regulatory Reference (BWMR 2022 Schema)",
        source_type="curated_regulatory_reference",
        cadence="monthly",
        publication_date=date(2026, 9, 10),
        retrieved_at=BASELINE_TIMESTAMP,
        content_hash="sha256:curated_bwmr_2022_v1",
        license_notes="Curated reference summary pending live CPCB EPR registry scrape/API.",
        quality_tier="primary_official",
        limitations="Feedstock tonnages vary sharply across 2W/3W LFP packs and stationary BESS.",
    ),
    SourceRecordSchema(
        source_id="src-rec-hydromet-bench-02",
        canonical_url="https://example.invalid/illustrative/hydromet-blackmass-benchmark",
        title="[CURATED BENCHMARK] Mechanical-Hydrometallurgical Li-ion Black-Mass Flowsheet",
        publisher="Industria Curated Process Reference",
        source_type="curated_process_benchmark",
        cadence="annual",
        publication_date=date(2026, 10, 1),
        retrieved_at=BASELINE_TIMESTAMP,
        content_hash="sha256:curated_hydromet_v1",
        license_notes="Flowsheet boundary benchmark; India CAPEX/OPEX unknown pending EPC quotes.",
        quality_tier="industry_filing",
        limitations="Reagent and ZLD brine crystalliser CAPEX depend on plant scale and state.",
    ),
    SourceRecordSchema(
        source_id="src-demo-lfp-study-a",
        canonical_url="https://example.invalid/illustrative/lfp-direct-study-a",
        title="[ILLUSTRATIVE FIXTURE] Direct LFP Relithiation Trial (Lab Scrap Basis)",
        publisher="Illustrative Phase 0 Research Placeholder (Study A)",
        source_type="research_placeholder",
        cadence="annual",
        publication_date=date(2026, 8, 15),
        retrieved_at=BASELINE_TIMESTAMP,
        content_hash="sha256:illustrative_lfp_a",
        license_notes="Lab batch study on clean factory trimmings; NOT industrial EOL cells.",
        quality_tier="peer_reviewed",
        limitations="Tested only on pristine factory scrap with zero Al/Cu/binder contamination.",
    ),
    SourceRecordSchema(
        source_id="src-demo-lfp-study-b",
        canonical_url="https://example.invalid/illustrative/lfp-direct-study-b",
        title="[ILLUSTRATIVE FIXTURE] Direct LFP Regeneration on Mixed EOL Cells (Study B)",
        publisher="Illustrative Phase 0 Research Placeholder (Study B)",
        source_type="research_placeholder",
        cadence="annual",
        publication_date=date(2026, 9, 25),
        retrieved_at=BASELINE_TIMESTAMP,
        content_hash="sha256:illustrative_lfp_b",
        license_notes="Mixed EOL cell feedstock; Al/Cu impurities degrade capacity retention.",
        quality_tier="peer_reviewed",
        limitations="No continuous TRL 6–7 pilot validation completed yet.",
    ),
    SourceRecordSchema(
        source_id="src-rec-pyromet-bench-03",
        canonical_url="https://example.invalid/illustrative/pyromet-slag-hydromet-reference",
        title="[CURATED BENCHMARK] Pyrometallurgical Smelting & Slag Refining Limits",
        publisher="Industria Curated Process Reference",
        source_type="curated_process_benchmark",
        cadence="annual",
        publication_date=date(2026, 9, 18),
        retrieved_at=BASELINE_TIMESTAMP,
        content_hash="sha256:curated_pyromet_v1",
        license_notes="Commercial benchmark for Co/Ni-rich packs; unfavourable for pure LFP.",
        quality_tier="industry_filing",
        limitations="Burns graphite and traps Li in slag unless secondary slag leaching is added.",
    ),
]


def _build_li_ion_process_routes(run_id: str, now: datetime) -> list[ProcessRouteSchema]:
    """Construct competing Li-ion/LFP routes with strict 8-stage Material Journey separation."""
    src_map = {s.source_id: s for s in RECYCLING_SOURCES}

    hydromet_stages = [
        ProcessStageSchema(
            stage_order=1,
            stage_name="Waste source",
            description="EOL EV 2W/3W/4W packs, BESS modules, and gigafactory electrode scrap.",
            scale_tier="commercial",
        ),
        ProcessStageSchema(
            stage_order=2,
            stage_name="Collection & EPR aggregation",
            description="OEM reverse logistics and authorised CPCB aggregators under BWMR 2022.",
            scale_tier="commercial",
        ),
        ProcessStageSchema(
            stage_order=3,
            stage_name="Sorting & safe discharge",
            description="Chemistry sorting (LFP vs. NMC) and brine/ohmic discharge to < 0.5 V.",
            scale_tier="commercial",
            energy_kwh_per_t=45.0,
            unknown_metrics=["water_m3_per_t"],
        ),
        ProcessStageSchema(
            stage_order=4,
            stage_name="Dismantling / preprocessing",
            description=(
                "Nitrogen-blanketed shredding, thermal dryer, and Cu/Al separation "
                "producing active black-mass powder."
            ),
            scale_tier="commercial",
            recovery_yield_pct=96.0,
            energy_kwh_per_t=280.0,
            residue_notes="Off-gas scrubbed for HF/VOCs; recovered Cu/Al sold as metal scrap.",
        ),
        ProcessStageSchema(
            stage_order=5,
            stage_name="Extraction / leaching",
            description="H2SO4 + H2O2 reductive leaching and Fe/Al/Cu/F impurity removal.",
            scale_tier="commercial",
            chemicals_reagents=["H2SO4", "H2O2", "NaOH"],
            effluent_emissions_notes=(
                "Requires Zero Liquid Discharge (ZLD) crystallisation for Na2SO4 brine."
            ),
            unknown_metrics=["water_m3_per_t"],
        ),
        ProcessStageSchema(
            stage_order=6,
            stage_name="Refining & salt precipitation",
            description="Solvent extraction (Ni/Co/Mn if present) and Na2CO3 carbonation.",
            scale_tier="commercial",
            recovery_yield_pct=88.0,
            purity_pct=99.2,
            chemicals_reagents=["Na2CO3", "Ion-exchange resin"],
        ),
        ProcessStageSchema(
            stage_order=7,
            stage_name="Recovered product",
            description=(
                "Technical/battery-grade Li2CO3 (99.2%–99.5% after polishing), "
                "sulfates, and graphite cake."
            ),
            scale_tier="commercial",
            recovery_yield_pct=85.0,
            purity_pct=99.2,
        ),
        ProcessStageSchema(
            stage_order=8,
            stage_name="End market",
            description=(
                "Domestic Li2CO3/LiOH conversion & Indian CAM/pCAM qualification under PLI ACC."
            ),
            scale_tier="commercial",
        ),
    ]

    direct_stages = [
        ProcessStageSchema(
            stage_order=1,
            stage_name="Waste source",
            description="Pristine LFP factory trimmings (Study A) vs. mixed EOL cells (Study B).",
            scale_tier="laboratory",
        ),
        ProcessStageSchema(
            stage_order=2,
            stage_name="Collection & chemistry lock",
            description="Requires strict single-chemistry LFP sorting; NMC spoils lattice purity.",
            scale_tier="pilot",
        ),
        ProcessStageSchema(
            stage_order=3,
            stage_name="Sorting & cell opening",
            description="Mechanical delamination separating cathode Al foil without shredding.",
            scale_tier="pilot",
            unknown_metrics=["energy_kwh_per_t", "water_m3_per_t"],
        ),
        ProcessStageSchema(
            stage_order=4,
            stage_name="Delamination / binder stripping",
            description=(
                "Solvent/aqueous delamination preserving olivine LiFePO4 crystal lattice."
            ),
            scale_tier="pilot",
            chemicals_reagents=["Aqueous alkaline / green solvent"],
            unknown_metrics=["recovery_yield_pct"],
        ),
        ProcessStageSchema(
            stage_order=5,
            stage_name="Hydrothermal / solid relithiation",
            description="Sub-critical LiOH/Li2CO3 relithiation replenishing Li vacancies.",
            scale_tier="laboratory",
            recovery_yield_pct=74.0,
            chemicals_reagents=["LiOH", "Ascorbic acid"],
            residue_notes=(
                "Study A claims 88% on pristine scrap; Study B drops to 74% with Al/Cu fouling."
            ),
        ),
        ProcessStageSchema(
            stage_order=6,
            stage_name="Thermal annealing",
            description="Carbon-coating sintering under Ar/N2 to restore conductivity.",
            scale_tier="laboratory",
            unknown_metrics=["energy_kwh_per_t"],
        ),
        ProcessStageSchema(
            stage_order=7,
            stage_name="Recovered product",
            description="Regenerated LFP cathode powder (requires >2,000-cycle OEM qualification).",
            scale_tier="laboratory",
            purity_pct=98.5,
        ),
        ProcessStageSchema(
            stage_order=8,
            stage_name="End market",
            description="Potential closed-loop LFP supply once TRL 6–7 continuous pilot is proven.",
            scale_tier="pilot",
        ),
    ]

    pyro_stages = [
        ProcessStageSchema(
            stage_order=1,
            stage_name="Waste source",
            description="Unsorted mixed Li-ion modules (higher-Co/Ni packs offset furnace cost).",
            scale_tier="commercial",
        ),
        ProcessStageSchema(
            stage_order=2,
            stage_name="Collection & coarse sorting",
            description="Minimal disassembly needed; discharged modules fed directly.",
            scale_tier="commercial",
        ),
        ProcessStageSchema(
            stage_order=3,
            stage_name="High-temperature smelting",
            description=(
                "1,250–1,450°C smelting burns organics/graphite, yielding Co-Ni-Cu matte "
                "and Li-Al silicate slag."
            ),
            scale_tier="commercial",
            energy_kwh_per_t=1450.0,
            effluent_emissions_notes=(
                "High HF off-gas treatment load; anode graphite combusted as reductant."
            ),
        ),
        ProcessStageSchema(
            stage_order=4,
            stage_name="Alloy & slag hydrometallurgy",
            description="Secondary acid leach needed to extract Li from silicate slag.",
            scale_tier="commercial",
            recovery_yield_pct=55.0,
            chemicals_reagents=["H2SO4", "Limestone flux"],
            residue_notes="Li lost without slag hydromet; LFP lacks Co/Ni alloy revenue.",
        ),
        ProcessStageSchema(
            stage_order=5,
            stage_name="Recovered product & market",
            description="Co/Ni/Cu alloy intermediates; uncompetitive for pure LFP circularity.",
            scale_tier="commercial",
        ),
    ]

    unknown_economics = {
        "status": "unknown",
        "capex_inr_crore": None,
        "opex_inr_per_t": None,
        "required_measurements": [
            "India EPC plant quote (1,000–5,000 TPA black-mass line)",
            "ZLD brine evaporator & scrubber utility load",
            "GIDC/MIDC reagent & hazardous waste TSDF tipping cost",
        ],
    }

    return [
        ProcessRouteSchema(
            route_id="route-li-hydromet-commercial",
            opportunity_id="opp-li-blackmass-hydromet",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_category="recycling",
            material_name="Battery Black Mass (Mixed / LFP-NMC)",
            route_name=(
                "Mechanical Preprocessing + Hydrometallurgical Leaching & Salt Recovery"
            ),
            trl_scale="commercial",
            trl_level=8,
            feedstock_basis=(
                "End-of-life EV/BESS shredded black mass after Cu/Al mechanical separation"
            ),
            recovery_definition=(
                "Elemental mass recovered into Li2CO3 (>=99.2%) per kg Li in black-mass feed"
            ),
            stages=hydromet_stages,
            entity_ids=["ent-mat-black-mass", "ent-proc-li-hydromet", "ent-mat-li2co3"],
            reagents=["H2SO4", "H2O2", "NaOH", "Na2CO3"],
            machinery=[
                "Nitrogen-inert shredder & thermal dryer",
                "Eddy-current & zig-zag air classifier",
                "Acid leach reactor & filter press",
                "SX-EW circuit, Li2CO3 crystalliser & ZLD evaporator",
            ],
            emissions_effluent_notes=(
                "HF off-gas scrubbing + ZLD Na2SO4 crystallisation required under CPCB norms."
            ),
            capex_basis=unknown_economics,
            opex_basis=unknown_economics,
            boundary_notes=(
                "Commercial hydromet benchmark; pure LFP economics sensitive to Li2CO3 prices."
            ),
            last_verified_at=now,
            source_id="src-rec-hydromet-bench-02",
            source_title=src_map["src-rec-hydromet-bench-02"].title,
            source_url=src_map["src-rec-hydromet-bench-02"].canonical_url,
            publication_date=src_map["src-rec-hydromet-bench-02"].publication_date,
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
        ProcessRouteSchema(
            route_id="route-lfp-direct-pilot",
            opportunity_id="opp-lfp-direct-cathode",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_category="recycling",
            material_name="LFP Cathode Powder (LiFePO4)",
            route_name="Direct LFP Cathode Relithiation & Crystal Regeneration",
            trl_scale="pilot",
            trl_level=5,
            feedstock_basis=(
                "Single-chemistry LFP factory scrap (Study A) vs. mixed EOL cells (Study B)"
            ),
            recovery_definition=(
                "Relithiated functional LiFePO4 cathode mass vs. input cathode active material"
            ),
            stages=direct_stages,
            entity_ids=["ent-mat-lfp", "ent-proc-lfp-direct"],
            reagents=["LiOH", "Ascorbic acid / reducing agent", "Carbon-coating precursor"],
            machinery=[
                "Preservative delamination bath",
                "Hydrothermal relithiation autoclave",
                "Inert-atmosphere rotary sintering kiln",
            ],
            emissions_effluent_notes=(
                "Lower acid & ZLD brine load than hydromet, but sensitive to Al/Cu impurities."
            ),
            capex_basis=unknown_economics,
            opex_basis=unknown_economics,
            boundary_notes=(
                "WARNING: Combines lab batch data (TRL 3–4, 88%) with EOL pilot bounds (TRL 5)."
            ),
            last_verified_at=now,
            source_id="src-demo-lfp-study-b",
            source_title=src_map["src-demo-lfp-study-b"].title,
            source_url=src_map["src-demo-lfp-study-b"].canonical_url,
            publication_date=src_map["src-demo-lfp-study-b"].publication_date,
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
        ProcessRouteSchema(
            route_id="route-li-pyromet-hydromet-hybrid",
            opportunity_id="opp-li-blackmass-hydromet",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_category="recycling",
            material_name="Mixed Li-ion Packs (Non-optimal for LFP)",
            route_name="Pyrometallurgical Smelting + Secondary Slag Hydrometallurgy",
            trl_scale="commercial",
            trl_level=9,
            feedstock_basis=(
                "Unsorted mixed Li-ion modules (higher-Co/Ni packs needed for alloy credits)"
            ),
            recovery_definition=(
                "Co/Ni alloy recovery (~90%+) plus secondary slag Li leaching (~50–60%)"
            ),
            stages=pyro_stages,
            entity_ids=["ent-mat-black-mass", "ent-proc-li-pyromet"],
            reagents=["Limestone/silica flux", "H2SO4 (for slag leach stage)"],
            machinery=[
                "Electric arc / shaft smelter + fluoride gas scrubber",
                "Slag granulation & secondary leach train",
            ],
            emissions_effluent_notes=(
                "Combusts anode graphite & binder (high Scope 1 CO2) and loses Li without slag "
                "hydromet."
            ),
            capex_basis=unknown_economics,
            opex_basis=unknown_economics,
            boundary_notes=(
                "Dealbreaker warning for LFP fleets: pure LFP lacks Co/Ni credits to fund smelting."
            ),
            last_verified_at=now,
            source_id="src-rec-pyromet-bench-03",
            source_title=src_map["src-rec-pyromet-bench-03"].title,
            source_url=src_map["src-rec-pyromet-bench-03"].canonical_url,
            publication_date=src_map["src-rec-pyromet-bench-03"].publication_date,
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
    ]


def _build_li_ion_findings(run_id: str, now: datetime) -> list[EvidenceFindingSchema]:
    src_map = {s.source_id: s for s in RECYCLING_SOURCES}
    raw_findings = [
        EvidenceFindingSchema(
            finding_id="find-rec-bwmr-feedstock-01",
            agent_id=AGENT_ID,
            run_id=run_id,
            title="BWMR 2022 EPR drives formal Li-ion black-mass collection channels",
            summary=(
                "Mandatory producer recovery targets steer EV 2W/3W & BESS scrap toward "
                "registered dismantlers."
            ),
            category="recycling_feedstock",
            geography="India",
            entity_ids=["ent-mat-black-mass", "ent-pol-bwmr-2022"],
            claim_type="official_statistic",
            claim=(
                "India's Battery Waste Management Rules (2022) mandate EPR recovery floors, "
                "creating traceable collection channels alongside manufacturing cell scrap."
            ),
            value=None,
            unit=None,
            period="FY26-FY30",
            event_date=date(2026, 9, 10),
            source_id="src-rec-bwmr-cpcb-01",
            source_url=src_map["src-rec-bwmr-cpcb-01"].canonical_url,
            source_title=src_map["src-rec-bwmr-cpcb-01"].title,
            publisher=src_map["src-rec-bwmr-cpcb-01"].publisher,
            publication_date=src_map["src-rec-bwmr-cpcb-01"].publication_date,
            retrieved_at=BASELINE_TIMESTAMP,
            evidence_excerpt_or_location="Schedule II EPR Recovery Targets",
            source_quality="Official statutory policy baseline (illustrative summary)",
            confidence_score=0.82,
            confidence_rationale=(
                "Policy framework verified; annual black-mass tonnage awaits live CPCB feed."
            ),
            limitations="Black-mass chemistry varies widely between NMC and LFP waste batches.",
            next_validation_step="Ingest live CPCB EPR portal registered-recycler disclosures.",
            status="needs_validation",
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "monthly", now=now),
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-rec-hydromet-li-yield-02",
            agent_id=AGENT_ID,
            run_id=run_id,
            title="[BENCHMARK] Commercial hydromet recovery yields ~85% Li into Li2CO3",
            summary=(
                "Acid leaching recovers Co/Ni/Mn and precipitates Li2CO3 with ZLD brine load."
            ),
            category="recycling_process_yield",
            geography="Global / India Reference",
            entity_ids=["ent-mat-black-mass", "ent-proc-li-hydromet", "ent-mat-li2co3"],
            claim_type="company_claim",
            claim=(
                "Commercial hydrometallurgical black-mass lines achieve ~85%–88% Li leaching "
                "recovery into 99.2% Li2CO3, subject to reagent and ZLD crystalliser load."
            ),
            value=85.0,
            unit="%_li_recovery",
            period="2026",
            event_date=date(2026, 10, 1),
            source_id="src-rec-hydromet-bench-02",
            source_url=src_map["src-rec-hydromet-bench-02"].canonical_url,
            source_title=src_map["src-rec-hydromet-bench-02"].title,
            publisher=src_map["src-rec-hydromet-bench-02"].publisher,
            publication_date=src_map["src-rec-hydromet-bench-02"].publication_date,
            retrieved_at=BASELINE_TIMESTAMP,
            evidence_excerpt_or_location="Commercial Flowsheet Section 3",
            source_quality="Commercial flowsheet benchmark (India CAPEX/OPEX unquoted)",
            confidence_score=0.72,
            confidence_rationale=(
                "Mature multi-plant flowsheet; India reagent/ZLD OPEX awaits EPC quotes."
            ),
            limitations="CAPEX, OPEX, and water m3/t remain unknown for greenfield India.",
            next_validation_step="Collect verified Indian hydromet EPC mass-balance quotes.",
            status="needs_validation",
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-rec-lfp-direct-lab-88",
            agent_id=AGENT_ID,
            run_id=run_id,
            title="[LAB ONLY] Direct LFP relithiation Study A reports 88% on pristine scrap",
            summary=(
                "Hydrothermal relithiation on clean factory scrap achieves 88% Li recovery "
                "at lab scale."
            ),
            category="direct_lfp_recovery",
            geography="Global Lab",
            entity_ids=["ent-mat-lfp", "ent-proc-lfp-direct"],
            claim_type="research_result",
            claim="Lab batch Study A reports 88% Li recovery on clean LFP cathode trimmings.",
            value=88.0,
            unit="%_li_recovery",
            period="2026",
            event_date=date(2026, 8, 15),
            source_id="src-demo-lfp-study-a",
            source_url=src_map["src-demo-lfp-study-a"].canonical_url,
            source_title=src_map["src-demo-lfp-study-a"].title,
            publisher=src_map["src-demo-lfp-study-a"].publisher,
            publication_date=src_map["src-demo-lfp-study-a"].publication_date,
            retrieved_at=BASELINE_TIMESTAMP,
            evidence_excerpt_or_location="Table 2 (Lab batch)",
            source_quality="Laboratory scale (TRL 3) — NOT EOL commercial performance",
            confidence_score=0.45,
            confidence_rationale="Lab-only sample on pristine foil; conflicts with Study B.",
            limitations="Cannot be extrapolated to mixed end-of-life EV battery packs.",
            next_validation_step="Validate continuous impurity removal at TRL 5–6 pilot.",
            status="needs_validation",
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-rec-lfp-direct-eol-74",
            agent_id=AGENT_ID,
            run_id=run_id,
            title="[LAB / PILOT] Direct LFP Study B reports 74% recovery on mixed EOL cells",
            summary="Al/Cu contamination and binder degradation lower recovery to 74%.",
            category="direct_lfp_recovery",
            geography="Global Lab",
            entity_ids=["ent-mat-lfp", "ent-proc-lfp-direct"],
            claim_type="research_result",
            claim="Study B reports 74% Li recovery on aged EOL LFP cells due to Al/Cu fouling.",
            value=74.0,
            unit="%_li_recovery",
            period="2026",
            event_date=date(2026, 9, 25),
            source_id="src-demo-lfp-study-b",
            source_url=src_map["src-demo-lfp-study-b"].canonical_url,
            source_title=src_map["src-demo-lfp-study-b"].title,
            publisher=src_map["src-demo-lfp-study-b"].publisher,
            publication_date=src_map["src-demo-lfp-study-b"].publication_date,
            retrieved_at=BASELINE_TIMESTAMP,
            evidence_excerpt_or_location="Section 4.1 (Mixed EOL batch)",
            source_quality="Bench/early-pilot scale (TRL 4–5)",
            confidence_score=0.52,
            confidence_rationale="Captures EOL degradation vs. Study A; lacks commercial demo.",
            limitations="Zero continuous Indian pilot OPEX or OEM cycle qualification verified.",
            next_validation_step="Require TRL 6 continuous demonstration mass balance.",
            status="needs_validation",
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
        EvidenceFindingSchema(
            finding_id="find-rec-pyro-limit-03",
            agent_id=AGENT_ID,
            run_id=run_id,
            title="Pyrometallurgical smelting loses Li to slag and combusts graphite",
            summary="Smelting consumes ~1,450 kWh/t and traps Li without slag hydromet.",
            category="recycling_process_comparison",
            geography="Global Benchmark",
            entity_ids=["ent-mat-black-mass", "ent-proc-li-pyromet"],
            claim_type="estimate",
            claim=(
                "Pyrometallurgical smelting (~1,450 kWh/t) recovers ~55% Li only with secondary "
                "slag leaching, destroying anode graphite and failing LFP economics."
            ),
            value=55.0,
            unit="%_li_slag_recovery",
            period="2026",
            event_date=date(2026, 9, 18),
            source_id="src-rec-pyromet-bench-03",
            source_url=src_map["src-rec-pyromet-bench-03"].canonical_url,
            source_title=src_map["src-rec-pyromet-bench-03"].title,
            publisher=src_map["src-rec-pyromet-bench-03"].publisher,
            publication_date=src_map["src-rec-pyromet-bench-03"].publication_date,
            retrieved_at=BASELINE_TIMESTAMP,
            evidence_excerpt_or_location="Energy & Slag Balance Table",
            source_quality="Industry benchmark (Co/Ni plants; unfavourable for LFP)",
            confidence_score=0.76,
            confidence_rationale="Well-documented metallurgical boundary; India gate fee unknown.",
            limitations="High thermal energy and HF scrubbing requirement.",
            next_validation_step="Prioritise hydromet over pyromet for India's LFP stream.",
            status="needs_validation",
            freshness=compute_freshness_state(BASELINE_TIMESTAMP, "annual", now=now),
            is_illustrative=True,
        ),
    ]

    conflict_map = detect_claim_conflicts(raw_findings)
    return [
        f.model_copy(update={"conflicts": conflict_map.get(f.finding_id, [])})
        for f in raw_findings
    ]


def _build_li_ion_material_links(
    run_id: str, now: datetime
) -> list[MaterialMarketLinkSchema]:
    return [
        MaterialMarketLinkSchema(
            link_id="link-li-01-hs-feedstock",
            corridor_id=CORRIDOR_LI_ION_LFP,
            from_entity_id="ent-hs-85076000",
            to_entity_id="ent-mat-black-mass",
            relationship_type="generates_feedstock",
            stage_order=1,
            stage_label="Imported & domestic Li-ion cells enter EOL/manufacturing black mass",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_id=None,
            opportunity_id="opp-li-blackmass-hydromet",
            source_id="src-rec-bwmr-cpcb-01",
            finding_ids=["find-rec-bwmr-feedstock-01"],
            claim_type="official_statistic",
            confidence_score=0.82,
            assumptions=["BWMR 2022 EPR targets enforce formal return of EOL EV/BESS packs"],
            last_verified_at=now,
            is_illustrative=True,
        ),
        MaterialMarketLinkSchema(
            link_id="link-li-02-epr-policy",
            corridor_id=CORRIDOR_LI_ION_LFP,
            from_entity_id="ent-pol-bwmr-2022",
            to_entity_id="ent-mat-black-mass",
            relationship_type="regulated_by",
            stage_order=2,
            stage_label="BWMR 2022 mandates minimum recovery & registered-recycler sourcing",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_id=None,
            opportunity_id="opp-li-blackmass-hydromet",
            source_id="src-rec-bwmr-cpcb-01",
            finding_ids=["find-rec-bwmr-feedstock-01"],
            claim_type="official_statistic",
            confidence_score=0.82,
            assumptions=["CPCB EPR certificate trading prices mature across FY26-FY30"],
            last_verified_at=now,
            is_illustrative=True,
        ),
        MaterialMarketLinkSchema(
            link_id="link-li-03-hydromet-proc",
            corridor_id=CORRIDOR_LI_ION_LFP,
            from_entity_id="ent-mat-black-mass",
            to_entity_id="ent-proc-li-hydromet",
            relationship_type="processed_by",
            stage_order=3,
            stage_label="Commercial mechanical + hydromet leaching extracts Li/Co/Ni",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_id="route-li-hydromet-commercial",
            opportunity_id="opp-li-blackmass-hydromet",
            source_id="src-rec-hydromet-bench-02",
            finding_ids=["find-rec-hydromet-li-yield-02"],
            claim_type="company_claim",
            confidence_score=0.72,
            assumptions=["Feedstock segregated from excess Fe/halogen; ZLD available"],
            last_verified_at=now,
            is_illustrative=True,
        ),
        MaterialMarketLinkSchema(
            link_id="link-li-04-direct-proc",
            corridor_id=CORRIDOR_LI_ION_LFP,
            from_entity_id="ent-mat-lfp",
            to_entity_id="ent-proc-lfp-direct",
            relationship_type="processed_by",
            stage_order=3,
            stage_label="Pilot/Lab direct relithiation targets pristine LFP factory scrap",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_id="route-lfp-direct-pilot",
            opportunity_id="opp-lfp-direct-cathode",
            source_id="src-demo-lfp-study-b",
            finding_ids=["find-rec-lfp-direct-lab-88", "find-rec-lfp-direct-eol-74"],
            claim_type="research_result",
            confidence_score=0.49,
            assumptions=["Single-chemistry LFP sorting; TRL 6+ continuous pilot pending"],
            last_verified_at=now,
            is_illustrative=True,
        ),
        MaterialMarketLinkSchema(
            link_id="link-li-05-recovers-li2co3",
            corridor_id=CORRIDOR_LI_ION_LFP,
            from_entity_id="ent-proc-li-hydromet",
            to_entity_id="ent-mat-li2co3",
            relationship_type="recovers_material",
            stage_order=4,
            stage_label="Precipitates ~85% Li into technical/battery-grade Li2CO3",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_id="route-li-hydromet-commercial",
            opportunity_id="opp-li-blackmass-hydromet",
            source_id="src-rec-hydromet-bench-02",
            finding_ids=["find-rec-hydromet-li-yield-02"],
            claim_type="company_claim",
            confidence_score=0.72,
            assumptions=["99.5% battery-grade requires secondary ion-exchange polishing"],
            last_verified_at=now,
            is_illustrative=True,
        ),
        MaterialMarketLinkSchema(
            link_id="link-li-06-supplies-cathode",
            corridor_id=CORRIDOR_LI_ION_LFP,
            from_entity_id="ent-mat-li2co3",
            to_entity_id="ent-mkt-in-cathode",
            relationship_type="supplies_manufacturing",
            stage_order=5,
            stage_label="Feeds Indian cathode precursor & PLI ACC cell qualification",
            agent_id=AGENT_ID,
            run_id=run_id,
            route_id="route-li-hydromet-commercial",
            opportunity_id="opp-li-blackmass-hydromet",
            source_id="src-rec-hydromet-bench-02",
            finding_ids=["find-rec-hydromet-li-yield-02"],
            claim_type="estimate",
            confidence_score=0.68,
            assumptions=["Downstream OEM electrochemical cycle qualification passed"],
            last_verified_at=now,
            is_illustrative=True,
        ),
    ]


def build_recycling_route_comparison(
    routes: list[ProcessRouteSchema],
    entities: list[CanonicalEntitySchema],
    links: list[MaterialMarketLinkSchema],
    findings: list[EvidenceFindingSchema],
    sources: list[SourceRecordSchema],
    vertical: str = "li_ion_lfp",
) -> RecyclingRouteComparisonResponse:
    """Assemble route comparisons with explicit TRL, feedstock, and economics boundary warnings."""
    boundary_warnings: list[str] = []
    scales = {r.trl_scale for r in routes}
    if ("laboratory" in scales or "pilot" in scales) and "commercial" in scales:
        boundary_warnings.append(
            "Scale boundary warning: Compares commercial flowsheets against laboratory/pilot "
            "pathways. Do not treat lab yields (e.g. 88% on pristine scrap) as commercial data."
        )
    if len({r.feedstock_basis for r in routes}) > 1:
        boundary_warnings.append(
            "Feedstock boundary warning: Input feedstock compositions differ across routes "
            "(clean factory trimmings vs. mixed EOL shredded black mass vs. unsorted packs)."
        )
    if any(r.capex_basis.get("status") == "unknown" for r in routes):
        boundary_warnings.append(
            "Economics gate: India greenfield CAPEX/OPEX benchmarks are explicitly marked unknown "
            "pending verified local EPC equipment and ZLD effluent quotes."
        )

    return RecyclingRouteComparisonResponse(
        corridor_id=CORRIDOR_LI_ION_LFP if vertical == "li_ion_lfp" else f"corridor-{vertical}",
        vertical=vertical,
        routes=routes,
        boundary_warnings=boundary_warnings,
        entities=entities,
        material_links=links,
        findings=findings,
        sources=sources,
    )


def run_advanced_recycling_agent(
    provider: ModelProvider,
    request: AdvancedRecyclingRunRequest | None = None,
    db: Session | None = None,
) -> AgentRunRecordSchema:
    """Execute Agent 2 (Li-ion/LFP primary vertical slice) and persist graph & routes."""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    req = request or AdvancedRecyclingRunRequest()
    target_verticals = req.verticals or ["li_ion_lfp"]
    run_id = f"run-rec-{uuid4().hex[:8]}"

    warnings: list[str] = []
    if any(v != "li_ion_lfp" for v in target_verticals):
        deferred = [v for v in target_verticals if v != "li_ion_lfp"]
        warnings.append(
            f"Per ADR 0002 flagship priority order, verticals {deferred} are deferred "
            "to the next expansion slice."
        )

    sources = list(RECYCLING_SOURCES)
    entities = list(RECYCLING_ENTITIES)
    routes = _build_li_ion_process_routes(run_id=run_id, now=started)
    findings = _build_li_ion_findings(run_id=run_id, now=started)
    links = _build_li_ion_material_links(run_id=run_id, now=started)
    source_mode = "curated_recycling_corpus"
    is_illustrative = True

    if req.use_live_literature:
        scout_res = scout_openalex_works(
            query="lithium iron phosphate battery black mass hydrometallurgical direct recycling",
            agent_id=AGENT_ID,
            run_id=run_id,
            entity_ids=["ent-mat-black-mass", "ent-mat-lfp"],
            category="recycling_literature",
            timeout_seconds=min(get_settings().ai_request_timeout_seconds, 15),
        )
        warnings.extend(scout_res.warnings)
        if scout_res.sources and scout_res.findings:
            sources.extend(scout_res.sources)
            findings.extend(scout_res.findings)
            source_mode = "openalex_live"
            is_illustrative = False

    finished = datetime.now(UTC)
    duration_ms = max(1, int((time.perf_counter() - t0) * 1000))
    audit_id = f"aud-rec-{uuid4().hex[:8]}"

    audit_event = AuditEventSchema(
        event_id=audit_id,
        entity_type="agent_run",
        entity_id=run_id,
        action="advanced_recycling_completed",
        actor=AGENT_ID,
        detail=(
            f"Evaluated {len(routes)} recycling routes and {len(links)} material links "
            f"({source_mode}); preserved {sum(1 for f in findings if f.conflicts)} conflicts."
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
        source_mode=source_mode,  # type: ignore[arg-type]
        observations_ingested=len(routes),
        findings_emitted=len(findings),
        warnings=warnings,
        audit_event_id=audit_id,
        is_illustrative=is_illustrative,
    )

    finding_opp_map = {
        "find-rec-bwmr-feedstock-01": "opp-li-blackmass-hydromet",
        "find-rec-hydromet-li-yield-02": "opp-li-blackmass-hydromet",
        "find-rec-lfp-direct-lab-88": "opp-lfp-direct-cathode",
        "find-rec-lfp-direct-eol-74": "opp-lfp-direct-cathode",
        "find-rec-pyro-limit-03": "opp-li-blackmass-hydromet",
    }

    if db is not None:
        from app.services.research_store import ensure_anchor_workspace_seeded

        ensure_anchor_workspace_seeded(db)
        persist_graph_agent_batch(
            db=db,
            sources=sources,
            entities=entities,
            routes=routes,
            links=links,
            findings=findings,
            run_record=run_record,
            audit_event=audit_event,
            finding_opportunity_map=finding_opp_map,
        )

    return run_record


def get_recycling_comparison_view(
    db: Session,
    vertical: str = "li_ion_lfp",
    material: str | None = None,
) -> RecyclingRouteComparisonResponse:
    """Load persisted Agent 2 routes, boundary warnings, entities, links, and findings."""
    from app.services.research_store import ensure_anchor_workspace_seeded

    ensure_anchor_workspace_seeded(db)
    routes = load_process_routes_from_db(
        db,
        agent_id=AGENT_ID,
        route_category="recycling",
        material_needle=material,
    )
    if not routes:
        from app.providers.base import MockModelProvider

        run_advanced_recycling_agent(provider=MockModelProvider(), db=db)
        routes = load_process_routes_from_db(
            db,
            agent_id=AGENT_ID,
            route_category="recycling",
            material_needle=material,
        )

    corridor_id = CORRIDOR_LI_ION_LFP if vertical == "li_ion_lfp" else f"corridor-{vertical}"
    links = load_material_links_from_db(db, corridor_id=corridor_id, agent_id=AGENT_ID)
    entity_ids = (
        {e for r in routes for e in r.entity_ids}
        | {lk.from_entity_id for lk in links}
        | {lk.to_entity_id for lk in links}
    )
    entities = load_entities_from_db(db, entity_ids=entity_ids or None)
    findings = load_findings_from_db(db, agent_id=AGENT_ID)
    all_sources = {s.source_id: s for s in load_sources_from_db(db)}
    used_source_ids = (
        {r.source_id for r in routes}
        | {lk.source_id for lk in links}
        | {f.source_id for f in findings}
    )
    sources = [all_sources[sid] for sid in used_source_ids if sid in all_sources]

    return build_recycling_route_comparison(
        routes=routes,
        entities=entities,
        links=links,
        findings=findings,
        sources=sources,
        vertical=vertical,
    )


def get_recycling_agent_runs(db: Session) -> list[AgentRunRecordSchema]:
    """Return Agent 2 execution runs ordered newest first."""
    return load_agent_runs_from_db(db, agent_id=AGENT_ID)
