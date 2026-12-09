"""Curated strategic HS 2022 corridor catalog & HS 2012/2017/2022 concordance resolver."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.domain import (
    HsConcordanceItemSchema,
    HsConcordanceResolutionSchema,
    SectorVertical,
)


@dataclass(frozen=True)
class StrategicHsSpec:
    """Internal catalog record mapping strategic corridors & WCO concordance."""

    hs_code_8: str
    hs6_code: str
    sector_vertical: SectorVertical
    commodity_label: str
    hs2022_code: str
    hs2017_code: str | None
    hs2012_code: str | None
    split_merge_flag: str
    concordance_note: str
    hs_chapter_label: str
    application_label: str
    buyer_sector_label: str
    policy_levers: tuple[str, ...]
    opportunity_id: str | None = None

    def to_schema(self) -> HsConcordanceItemSchema:
        """Serialize to typed API contract."""
        return HsConcordanceItemSchema(
            hs_code_8=self.hs_code_8,
            hs6_code=self.hs6_code,
            sector_vertical=self.sector_vertical,
            commodity_label=self.commodity_label,
            hs2022_code=self.hs2022_code,
            hs2017_code=self.hs2017_code,
            hs2012_code=self.hs2012_code,
            split_merge_flag=self.split_merge_flag,  # type: ignore[arg-type]
            concordance_note=self.concordance_note,
            application_label=self.application_label,
            buyer_sector_label=self.buyer_sector_label,
            policy_levers=list(self.policy_levers),
            opportunity_id=self.opportunity_id,
            is_active=True,
        )


STRATEGIC_HS_CATALOG: tuple[StrategicHsSpec, ...] = (
    # 1. Lithium & Battery Materials (9 strategic corridors)
    StrategicHsSpec(
        hs_code_8="85076000",
        hs6_code="850760",
        sector_vertical="li_ion_battery",
        commodity_label="Lithium-ion Accumulators (Cells & Packs)",
        hs2022_code="850760",
        hs2017_code="850760",
        hs2012_code="850760",
        split_merge_flag="one_to_one",
        concordance_note="HS 2022 8507.60 stable across HS 2012/2017/2022.",
        hs_chapter_label="Ch. 85 — Electrical & Battery Cells",
        application_label="App: EV & BESS Cell Assembly",
        buyer_sector_label="Sector: Indian EV OEMs & Grid Storage",
        policy_levers=("PLI ACC", "Battery Waste Management Rules (EPR)", "BCD 20% (cells/packs)"),
        opportunity_id="opp-li-blackmass-hydromet",
    ),
    StrategicHsSpec(
        hs_code_8="85079090",
        hs6_code="850790",
        sector_vertical="li_ion_battery",
        commodity_label="Battery Separators, Electrodes & Cell Parts",
        hs2022_code="850790",
        hs2017_code="850790",
        hs2012_code="850790",
        split_merge_flag="one_to_one",
        concordance_note="Includes non-Li-ion accumulator parts; adjust partner check.",
        hs_chapter_label="Ch. 85 — Electrical & Battery Cells",
        application_label="App: Separator, Can & Terminal Assembly",
        buyer_sector_label="Sector: Indian Cell Gigafactories",
        policy_levers=("PLI ACC Domestic Value Addition",),
        opportunity_id="opp-lfp-direct-cathode",
    ),
    StrategicHsSpec(
        hs_code_8="28369100",
        hs6_code="283691",
        sector_vertical="li_ion_battery",
        commodity_label="Lithium Carbonates",
        hs2022_code="283691",
        hs2017_code="283691",
        hs2012_code="283691",
        split_merge_flag="one_to_one",
        concordance_note="HS 2022 2836.91 stable across HS 2012/2017/2022.",
        hs_chapter_label="Ch. 28 — Inorganic Battery Chemicals",
        application_label="App: LFP Cathode & Electrolyte Salt Synthesis",
        buyer_sector_label="Sector: Indian Cathode & Cell Manufacturers",
        policy_levers=("Critical Minerals Mission", "PLI ACC Domestic Value Addition"),
        opportunity_id="opp-li-blackmass-hydromet",
    ),
    StrategicHsSpec(
        hs_code_8="28252000",
        hs6_code="282520",
        sector_vertical="li_ion_battery",
        commodity_label="Lithium Oxide & Hydroxide",
        hs2022_code="282520",
        hs2017_code="282520",
        hs2012_code="282520",
        split_merge_flag="one_to_one",
        concordance_note="HS 2022 2825.20 stable across HS 2012/2017/2022.",
        hs_chapter_label="Ch. 28 — Inorganic Battery Chemicals",
        application_label="App: High-Nickel & LFP Cathode Synthesis",
        buyer_sector_label="Sector: Indian Cathode & Cell Manufacturers",
        policy_levers=("Critical Minerals Duty Exemption Review", "PLI ACC"),
        opportunity_id="opp-lfp-direct-cathode",
    ),
    StrategicHsSpec(
        hs_code_8="38011000",
        hs6_code="380110",
        sector_vertical="li_ion_battery",
        commodity_label="Artificial Graphite (Anode Feedstock)",
        hs2022_code="380110",
        hs2017_code="380110",
        hs2012_code="380110",
        split_merge_flag="one_to_one",
        concordance_note="Broad artificial graphite code; includes EDM & steel electrode grades.",
        hs_chapter_label="Ch. 38 — Chemical & Anode Products",
        application_label="App: Li-ion Anode Active Material",
        buyer_sector_label="Sector: Indian Cell & Refractory Manufacturers",
        policy_levers=("Critical Minerals Mission",),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="25041090",
        hs6_code="250410",
        sector_vertical="li_ion_battery",
        commodity_label="Natural Graphite (Powder / Flakes)",
        hs2022_code="250410",
        hs2017_code="250410",
        hs2012_code="250410",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping HS 2012/2017/2022.",
        hs_chapter_label="Ch. 25 — Natural Minerals & Concentrates",
        application_label="App: Spherical Purified Graphite",
        buyer_sector_label="Sector: Anode & Crucible Manufacturers",
        policy_levers=("Critical Minerals Mission", "Mines & Minerals Amendment Act"),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="28429090",
        hs6_code="284290",
        sector_vertical="li_ion_battery",
        commodity_label="Mixed Metal Salts / LFP Cathode Precursors (NEC)",
        hs2022_code="284290",
        hs2017_code="284290",
        hs2012_code="284290",
        split_merge_flag="one_to_one",
        concordance_note="Residual heading; combine with ITC-HS 8-digit checks.",
        hs_chapter_label="Ch. 28 — Inorganic Battery Chemicals",
        application_label="App: LFP & NMC Precursor Synthesis",
        buyer_sector_label="Sector: Indian Cathode Active Material Producers",
        policy_levers=("PLI ACC Domestic Value Addition",),
        opportunity_id="opp-lfp-direct-cathode",
    ),
    StrategicHsSpec(
        hs_code_8="85491100",
        hs6_code="854911",
        sector_vertical="li_ion_battery",
        commodity_label="Spent Primary Cells & Lead/Li-ion Waste (HS2022)",
        hs2022_code="854911",
        hs2017_code="854810",
        hs2012_code="854810",
        split_merge_flag="split_from_prior",
        concordance_note="HS 2022 introduced 8549.11 split out of legacy HS 2017 8548.10.",
        hs_chapter_label="Ch. 85 — Battery & E-Waste Scrap",
        application_label="App: Black Mass Pre-Treatment Feedstock",
        buyer_sector_label="Sector: Indian Authorized Battery Recyclers",
        policy_levers=("Battery Waste Management Rules (EPR)", "Hazardous Waste Rules"),
        opportunity_id="opp-li-blackmass-hydromet",
    ),
    StrategicHsSpec(
        hs_code_8="85491300",
        hs6_code="854913",
        sector_vertical="li_ion_battery",
        commodity_label="Sorted Li-ion Battery Scrap & Black Mass",
        hs2022_code="854913",
        hs2017_code="854810",
        hs2012_code="854810",
        split_merge_flag="new_in_hs2022",
        concordance_note=(
            "Created in HS 2022 (8549.13) from legacy 8548.10; "
            "pre-2022 CAGR must aggregate under 8548.10."
        ),
        hs_chapter_label="Ch. 85 — Battery & E-Waste Scrap",
        application_label="App: Hydrometallurgical Li/Ni/Co Extraction",
        buyer_sector_label="Sector: Domestic Hydromet Refiners",
        policy_levers=("Battery Waste Management Rules (EPR)",),
        opportunity_id="opp-li-blackmass-hydromet",
    ),
    # 2. Solar PV & Components (5 strategic corridors)
    StrategicHsSpec(
        hs_code_8="85414300",
        hs6_code="854143",
        sector_vertical="solar_pv",
        commodity_label="Solar PV Modules / Panels (Assembled)",
        hs2022_code="854143",
        hs2017_code="854140",
        hs2012_code="854140",
        split_merge_flag="split_from_prior",
        concordance_note=(
            "HS 2022 8541.43 split from HS 2017 8541.40; "
            "compare pre-2022 series via WCO concordance."
        ),
        hs_chapter_label="Ch. 85 — Electrical & Battery Cells",
        application_label="App: Utility-Scale Solar EPC",
        buyer_sector_label="Sector: Indian Solar Developers & Integrators",
        policy_levers=("ALMM Mandate", "PLI High-Efficiency Solar PV", "BCD 40% (modules)"),
        opportunity_id="opp-solar-pv-recovery",
    ),
    StrategicHsSpec(
        hs_code_8="85414200",
        hs6_code="854142",
        sector_vertical="solar_pv",
        commodity_label="Solar Photovoltaic Cells (Unassembled)",
        hs2022_code="854142",
        hs2017_code="854140",
        hs2012_code="854140",
        split_merge_flag="split_from_prior",
        concordance_note="HS 2022 8541.42 split from HS 2017 8541.40 alongside 8541.43.",
        hs_chapter_label="Ch. 85 — Electrical & Battery Cells",
        application_label="App: Solar Module Assembly Lines",
        buyer_sector_label="Sector: ALMM Module Manufacturers",
        policy_levers=("ALMM List-II Cells", "BCD 25% (cells)", "PLI Solar PV"),
        opportunity_id="opp-solar-pv-recovery",
    ),
    StrategicHsSpec(
        hs_code_8="28046100",
        hs6_code="280461",
        sector_vertical="solar_pv",
        commodity_label="Solar / Electronic Grade Silicon (>=99.99%)",
        hs2022_code="280461",
        hs2017_code="280461",
        hs2012_code="280461",
        split_merge_flag="one_to_one",
        concordance_note="Includes semiconductor & polysilicon wafer feedstock.",
        hs_chapter_label="Ch. 28 — Silicon & Inorganic Feedstock",
        application_label="App: Ingot & Wafer Pulling",
        buyer_sector_label="Sector: Integrated Indian Solar Wafer Plants",
        policy_levers=("PLI High-Efficiency Solar PV Tranche-II",),
        opportunity_id="opp-solar-pv-recovery",
    ),
    StrategicHsSpec(
        hs_code_8="70071900",
        hs6_code="700719",
        sector_vertical="solar_pv",
        commodity_label="Tempered Low-Iron Solar Glass",
        hs2022_code="700719",
        hs2017_code="700719",
        hs2012_code="700719",
        split_merge_flag="one_to_one",
        concordance_note="Requires partner mirror check to separate solar vs architectural glass.",
        hs_chapter_label="Ch. 70 — Glass & Encapsulation",
        application_label="App: PV Module Encapsulation & Cullet Reuse",
        buyer_sector_label="Sector: Indian Solar Module Manufacturers",
        policy_levers=("Anti-Dumping Duty (ADD) Review", "E-Waste Solar PV Rules"),
        opportunity_id="opp-solar-pv-recovery",
    ),
    StrategicHsSpec(
        hs_code_8="39201099",
        hs6_code="392010",
        sector_vertical="solar_pv",
        commodity_label="PV Encapsulant / Ethylene Polymer Film",
        hs2022_code="392010",
        hs2017_code="392010",
        hs2012_code="392010",
        split_merge_flag="one_to_one",
        concordance_note="Includes non-PV polyethylene packaging films.",
        hs_chapter_label="Ch. 39 — Encapsulants & Backsheets",
        application_label="App: Solar Module Lamination",
        buyer_sector_label="Sector: Indian PV Encapsulant & Module Plants",
        policy_levers=("ADD on Solar EVA Film",),
        opportunity_id="opp-solar-pv-recovery",
    ),
    # 3. Critical Minerals (4 strategic corridors)
    StrategicHsSpec(
        hs_code_8="28220010",
        hs6_code="282200",
        sector_vertical="critical_minerals",
        commodity_label="Cobalt Oxides & Hydroxides",
        hs2022_code="282200",
        hs2017_code="282200",
        hs2012_code="282200",
        split_merge_flag="one_to_one",
        concordance_note="HS 2022 2822.00 stable across revisions.",
        hs_chapter_label="Ch. 28 — Critical Mineral Salts",
        application_label="App: NMC Cathodes & Hard-Metal Catalysts",
        buyer_sector_label="Sector: Battery Chemical & Specialty Refiners",
        policy_levers=("Critical Minerals Mission", "BCD Nil Exemption Review"),
        opportunity_id="opp-li-blackmass-hydromet",
    ),
    StrategicHsSpec(
        hs_code_8="75012000",
        hs6_code="750120",
        sector_vertical="critical_minerals",
        commodity_label="Nickel Oxide Sinters & MHP Intermediates",
        hs2022_code="750120",
        hs2017_code="750120",
        hs2012_code="750120",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping across HS revisions.",
        hs_chapter_label="Ch. 75 — Nickel Intermediates",
        application_label="App: Battery-Grade Nickel Sulfate Refining",
        buyer_sector_label="Sector: Indian Stainless & Precursor Plants",
        policy_levers=("Critical Minerals Mission",),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="28254000",
        hs6_code="282540",
        sector_vertical="critical_minerals",
        commodity_label="Nickel Oxides & Hydroxides",
        hs2022_code="282540",
        hs2017_code="282540",
        hs2012_code="282540",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping across HS revisions.",
        hs_chapter_label="Ch. 28 — Critical Mineral Salts",
        application_label="App: High-Nickel Cathode Precursor",
        buyer_sector_label="Sector: Indian CAM/pCAM Producers",
        policy_levers=("Critical Minerals Mission",),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="28273990",
        hs6_code="282739",
        sector_vertical="critical_minerals",
        commodity_label="Specialty Metal Chlorides (Li/Co/REE Processing)",
        hs2022_code="282739",
        hs2017_code="282739",
        hs2012_code="282739",
        split_merge_flag="one_to_one",
        concordance_note="Broad inorganic chloride basket; pair with 8-digit ITC-HS.",
        hs_chapter_label="Ch. 28 — Critical Mineral Salts",
        application_label="App: Hydromet Leaching & Refining",
        buyer_sector_label="Sector: Mineral Processing Facilities",
        policy_levers=("Critical Minerals Mission",),
        opportunity_id=None,
    ),
    # 4. Copper, Aluminium, Silver & Rare Earths (7 strategic corridors)
    StrategicHsSpec(
        hs_code_8="74031100",
        hs6_code="740311",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Refined Copper Cathodes",
        hs2022_code="740311",
        hs2017_code="740311",
        hs2012_code="740311",
        split_merge_flag="one_to_one",
        concordance_note="1:1 mapping HS 2012/2017/2022.",
        hs_chapter_label="Ch. 74 — Copper & Foil Value Chain",
        application_label="App: EV Busbars, Motor Windings & Foil",
        buyer_sector_label="Sector: Indian EV Powertrain & Grid OEMs",
        policy_levers=("BIS Copper Cathode QCO",),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="74040012",
        hs6_code="740400",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Copper Waste & Scrap (Secondary Feedstock)",
        hs2022_code="740400",
        hs2017_code="740400",
        hs2012_code="740400",
        split_merge_flag="one_to_one",
        concordance_note="HS 6-digit stable; 8-digit distinguishes copper alloy scrap.",
        hs_chapter_label="Ch. 74 — Copper & Foil Value Chain",
        application_label="App: Secondary Smelting & Continuous Rod",
        buyer_sector_label="Sector: Indian Secondary Copper Recyclers",
        policy_levers=("E-Waste Rules Secondary Metal Target",),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="76011010",
        hs6_code="760110",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Unwrought Aluminium (Not Alloyed)",
        hs2022_code="760110",
        hs2017_code="760110",
        hs2012_code="760110",
        split_merge_flag="one_to_one",
        concordance_note="1:1 mapping HS 2012/2017/2022.",
        hs_chapter_label="Ch. 76 — Aluminium & Module Frames",
        application_label="App: Battery Casings & PV Frames",
        buyer_sector_label="Sector: Indian Extrusion & EV Enclosure Plants",
        policy_levers=("BIS Aluminium QCO", "CBAM Export Exposure"),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="76020010",
        hs6_code="760200",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Aluminium Waste & Scrap (Remelt Feedstock)",
        hs2022_code="760200",
        hs2017_code="760200",
        hs2012_code="760200",
        split_merge_flag="one_to_one",
        concordance_note="High scrap import benchmark for low-carbon secondary remelting.",
        hs_chapter_label="Ch. 76 — Aluminium & Module Frames",
        application_label="App: Low-Carbon Secondary Ingots & PV Frames",
        buyer_sector_label="Sector: Indian Secondary Aluminium Smelters",
        policy_levers=("Aluminium Scrap Import Policy",),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="71069100",
        hs6_code="710691",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Silver Unwrought (PV Paste & E-Waste Recovery)",
        hs2022_code="710691",
        hs2017_code="710691",
        hs2012_code="710691",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping; major value driver in PV cell recovery.",
        hs_chapter_label="Ch. 71 — Precious Recovery Metals",
        application_label="App: Solar Metallization Paste & PCB Refining",
        buyer_sector_label="Sector: Indian PV Cell & Precious Refiners",
        policy_levers=("DGFT Bullion Rules",),
        opportunity_id="opp-solar-pv-recovery",
    ),
    StrategicHsSpec(
        hs_code_8="28053000",
        hs6_code="280530",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Rare-Earth Metals, Scandium & Yttrium",
        hs2022_code="280530",
        hs2017_code="280530",
        hs2012_code="280530",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping HS 2012/2017/2022.",
        hs_chapter_label="Ch. 28 — Rare Earths & Magnets",
        application_label="App: NdPr Alloying & Magnet Refining",
        buyer_sector_label="Sector: Indian EV Traction Motor & Defence OEMs",
        policy_levers=("Critical Minerals Mission", "IREL Domestic Separation"),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="28469090",
        hs6_code="284690",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Rare-Earth Compounds & Oxides (Excl. Cerium)",
        hs2022_code="284690",
        hs2017_code="284690",
        hs2012_code="284690",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping HS 2012/2017/2022.",
        hs_chapter_label="Ch. 28 — Rare Earths & Magnets",
        application_label="App: NdFeB Precursors & Phosphor Recovery",
        buyer_sector_label="Sector: Specialty Magnet & Catalyst Producers",
        policy_levers=("Critical Minerals Mission",),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="85051190",
        hs6_code="850511",
        sector_vertical="copper_alu_silver_ree",
        commodity_label="Permanent Magnets of Metal (EV/Wind NdFeB)",
        hs2022_code="850511",
        hs2017_code="850511",
        hs2012_code="850511",
        split_merge_flag="one_to_one",
        concordance_note="High China import dependency in EV & wind turbine rotors.",
        hs_chapter_label="Ch. 85 — Magnet & Motor Subassemblies",
        application_label="App: EV Traction Motors & Wind Generators",
        buyer_sector_label="Sector: Indian EV Powertrain & Wind OEMs",
        policy_levers=("PLI Auto Component AAT", "Rare Earth Export Controls Watch"),
        opportunity_id=None,
    ),
    # 5. E-Waste & Electronic Components (3 strategic corridors)
    StrategicHsSpec(
        hs_code_8="85492100",
        hs6_code="854921",
        sector_vertical="ewaste_pcb",
        commodity_label="Electrical & Electronic Waste (PCB Recovery, HS2022)",
        hs2022_code="854921",
        hs2017_code="854890",
        hs2012_code="854890",
        split_merge_flag="new_in_hs2022",
        concordance_note=(
            "Created in HS 2022 (8549.21) for WEEE/PCB scrap; "
            "prior years folded inside legacy HS 2017 8548.90."
        ),
        hs_chapter_label="Ch. 85 — Battery & E-Waste Scrap",
        application_label="App: Au/Pd/Cu PCB Hydrometallurgical Refining",
        buyer_sector_label="Sector: Indian E-Waste & Precious Refiners",
        policy_levers=("E-Waste (Management) Rules 2022", "Hazardous Waste PIC"),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="85340000",
        hs6_code="853400",
        sector_vertical="ewaste_pcb",
        commodity_label="Printed Circuit Boards (Bare PCBs)",
        hs2022_code="853400",
        hs2017_code="853400",
        hs2012_code="853400",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping HS 2012/2017/2022.",
        hs_chapter_label="Ch. 85 — Electronics & PCB Assembly",
        application_label="App: Telecom, EV BMS & Power Electronics",
        buyer_sector_label="Sector: Indian EMS & PCB Manufacturers",
        policy_levers=("SPECS / Electronics Component Scheme", "PLI IT Hardware"),
        opportunity_id=None,
    ),
    StrategicHsSpec(
        hs_code_8="85423100",
        hs6_code="854231",
        sector_vertical="ewaste_pcb",
        commodity_label="Electronic Integrated Circuits (Processors/MCUs)",
        hs2022_code="854231",
        hs2017_code="854231",
        hs2012_code="854231",
        split_merge_flag="one_to_one",
        concordance_note="Direct 1:1 mapping HS 2012/2017/2022.",
        hs_chapter_label="Ch. 85 — Electronics & PCB Assembly",
        application_label="App: Embedded EMS & Secondary IC Recovery",
        buyer_sector_label="Sector: Indian Electronics & Semiconductor OSAT",
        policy_levers=("India Semiconductor Mission",),
        opportunity_id=None,
    ),
)

CATALOG_BY_HS8: dict[str, StrategicHsSpec] = {s.hs_code_8: s for s in STRATEGIC_HS_CATALOG}


def lookup_catalog_spec(code: str) -> StrategicHsSpec | None:
    """Resolve exact 8-digit or 6-digit HS code inside the strategic catalog."""
    cleaned = "".join(ch for ch in code.strip() if ch.isdigit())
    if not cleaned:
        return None
    if cleaned in CATALOG_BY_HS8:
        return CATALOG_BY_HS8[cleaned]
    prefix6 = cleaned[:6]
    for spec in STRATEGIC_HS_CATALOG:
        if spec.hs6_code == prefix6:
            return spec
    return None


def resolve_hs_concordance(code: str) -> HsConcordanceResolutionSchema:
    """Resolve 6-digit or 8-digit codes across HS 2012/2017/2022 into active targets."""
    cleaned = "".join(ch for ch in code.strip() if ch.isdigit())
    if not cleaned:
        return HsConcordanceResolutionSchema(
            query_code=code,
            matched=False,
            resolution_note="Empty or non-numeric HS code query.",
        )

    exact = CATALOG_BY_HS8.get(cleaned)
    if exact is not None:
        return HsConcordanceResolutionSchema(
            query_code=code,
            matched=True,
            exact_match=exact.to_schema(),
            related_hs2022_targets=[exact.to_schema()],
            resolution_note=exact.concordance_note,
        )

    prefix6 = cleaned[:6]
    targets = [
        spec.to_schema()
        for spec in STRATEGIC_HS_CATALOG
        if prefix6 in (spec.hs6_code, spec.hs2022_code, spec.hs2017_code, spec.hs2012_code)
    ]
    if not targets:
        return HsConcordanceResolutionSchema(
            query_code=code,
            matched=False,
            resolution_note=f"No strategic HS corridor found matching '{cleaned}'.",
        )

    if len(targets) == 1:
        return HsConcordanceResolutionSchema(
            query_code=code,
            matched=True,
            exact_match=targets[0],
            related_hs2022_targets=targets,
            resolution_note=targets[0].concordance_note,
        )

    split_codes = ", ".join(t.hs_code_8 for t in targets)
    return HsConcordanceResolutionSchema(
        query_code=code,
        matched=True,
        exact_match=None,
        related_hs2022_targets=targets,
        resolution_note=(
            f"Legacy or parent code '{cleaned}' maps to {len(targets)} split HS 2022 targets: "
            f"{split_codes}. Aggregate prior years cautiously."
        ),
    )
