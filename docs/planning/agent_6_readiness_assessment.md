# INDUSTRIA INTELLIGENCE — Agent 6 Readiness Assessment & Architecture Plan (Revised)
## Critical Minerals & Materials Intelligence (India 2035 Horizon)

**Status:** Pre-Implementation Planning Only (No implementation started; no new agents or duplicate ingestion pipelines)  
**Canonical Alignment:** `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` v1.1 · ADRs 0001–0005 · Milestone 4.6 Acceptance (`1a920fe`)

---

## 1. Executive Assessment & Agent Boundaries (No Duplication)

Agents 1, 2, and 3 connect **downstream imports (`Agent 1`) -> secondary recycling (`Agent 2`) -> domestic manufacturing (`Agent 3`)** via `CanonicalEntityORM`, `ProcessRouteORM`, `MaterialMarketLinkORM`, and `EvidenceFindingORM`. **Agent 6 (`backend/app/agents/critical_minerals.py`)** fills the upstream primary & midstream refining layer without duplicating existing infrastructure:

| Agent | Owns | Agent 6 Consumes / Connects | Boundary Rule |
|---|---|---|---|
| **Agent 1 (Import Intelligence)** | UN Comtrade / Tradestat / DGCI&S ingestion, HHI, CAGR, mirror gaps (`TradeObservationORM`) | Upstream ore/concentrate & refined chemical trade exposure | Agent 6 queries `trade_observations` & `trade_analytics`; never builds a separate trade fetcher. |
| **Agent 2 (Advanced Recycling)** | Secondary recovery from EoL black mass, PV, e-waste (`ProcessRouteORM` category=`recycling`) | Benchmarks primary refined supply risk vs. secondary recovery | Agent 6 models **primary extraction & refining**; Agent 2 models **circular secondary recovery**. |
| **Agent 3 (Manufacturing Opportunity)** | Downstream cell/cathode/magnet/wafer manufacturing (`ProcessRouteORM` category=`manufacturing`) | Supplies mineral availability, geographic concentration, and purity qualification gates | Agent 6 supplies upstream `feeds_material` / `supplies_manufacturing` context; Agent 3 owns product economics. |
| **Agent 9 (Policy & Regulatory)** | Statutory notifications, tariffs, QCOs, EPR (`PolicyRegulationORM`) | Consumes NCMM, MMDR Act auctions, BCD exemptions, DAE atomic mineral restrictions | Policy ingestion stays in `policy_ingestion.py` (`needs_validation` gate). |

---

## 2. Validated Indian ITC-HS 8-Digit Schedule & Concordance Matrix

> **Critical Rule:** An HS code does **not** uniquely identify a single mineral when a tariff heading is a basket (`"Other"`), multi-metal grouping, or regulated mineral category. Basket codes must carry an explicit `specificity_flag` (`mineral_specific` | `multi_metal_basket` | `residual_other` | `restricted_atomic`) and **must never** be attributed 100% to a single mineral without partner/bill-of-entry corroboration.

### A. Existing Catalog Codes Relevant to Agent 6 (17 of 29 current codes — Verified `LIVE_PARTIAL` `CY2022–24`)

- **Li-ion & Graphite (5):** `28369100` (Lithium carbonates, `kg`), `28252000` (Lithium oxide/hydroxide, `kg`), `28429090` (Other salts of inorganic acids — **residual basket** covering LFP/pCAM salts, `kg`), `25041090` (Natural graphite other than in powder/flakes? *verify ITC-HS split vs `25041010` powder/flakes*, `kg`), `38011000` (Artificial graphite, `kg`).
- **Critical Minerals (4):** `28220010` (Cobalt oxides & hydroxides, `kg`), `28254000` (Nickel oxides & hydroxides, `kg`), `28273990` (Other chlorides — **residual multi-metal basket**, `kg`), `75012000` (Nickel oxide sinters & other intermediate products of nickel metallurgy, `kg`).
- **Cu / Al / Ag / REE (7):** `28053000` (Rare-earth metals, Sc & Y, whether or not intermixed/interalloyed, `kg`), `28469090` (Compounds of REE/Y/Sc excl. cerium — **multi-REE basket**, `kg`), `85051190` (Permanent magnets of metal excl. ferrite/specific — **multi-alloy basket**, `kg`), `74031100` (Refined copper cathodes, `kg`), `74040012` (Copper waste & scrap, `kg`), `76011010` (Unwrought aluminium not alloyed, `kg`), `71069100` (Unwrought silver, `kg`).
- **Solar Silicon (1):** `28046100` (Silicon containing `>= 99.99%` by weight of silicon, `kg`).

### B. Proposed New Upstream & Midstream ITC-HS Additions (Validated Descriptions, Units & Caveats)

| ITC-HS 8 | Exact Indian ITC-HS Description | Standard UQC | Target Mineral(s) | Specificity & Regulatory Caveat | Concordance (`2012->2017->2022`) |
|---|---|---|---|---|---|
| `26030000` | Copper ores and concentrates | `kg` / `TNE` | **Copper** | `mineral_specific` (concentrate bulk) | `one_to_one` (`260300`) |
| `26040000` | Nickel ores and concentrates | `kg` / `TNE` | **Nickel** | `mineral_specific` | `one_to_one` (`260400`) |
| `26050000` | Cobalt ores and concentrates | `kg` / `TNE` | **Cobalt** | `mineral_specific` | `one_to_one` (`260500`) |
| `26110000` | Tungsten ores and concentrates | `kg` / `TNE` | **Tungsten** | `mineral_specific` | `one_to_one` (`261100`) |
| `75021000` | Nickel, not alloyed (Unwrought nickel) | `kg` | **Nickel (Class 1)** | `mineral_specific` | `one_to_one` (`750210`) |
| `81052000` | Cobalt mattes and other intermediate products of cobalt metallurgy; unwrought cobalt; powders | `kg` | **Cobalt** | `mineral_specific` (covers both matte & metal powder) | `one_to_one` (`810520`) |
| `28461000` | Cerium compounds | `kg` | **Cerium (REE)** | `mineral_specific` (complements `28469090`) | `one_to_one` (`284610`) |
| `28046900` | Silicon: Other (`< 99.99%` by weight of silicon) | `kg` | **Silicon (MG-Si)** | `mineral_specific` (metallurgical grade) | `one_to_one` (`280469`) |
| `26122000` | Uranium or thorium ores and concentrates — Thorium ores and concentrates | `kg` / `TNE` | **Thorium / Monazite** | **`restricted_atomic`**: Regulated prescribed substance under India's Atomic Energy Act / DAE; do not model as open commercial trade | `one_to_one` (`261220`) |
| `25309099` | Mineral substances n.e.s. or included — Other: Other: Other | `kg` / `TNE` | Spodumene / Petalite *(partial)* | **`residual_other`**: Broad basket containing non-lithium minerals; **cannot** measure India lithium ore imports directly without customs manifest detail | `one_to_one` (`253090`) |
| `26179000` | Other ores and concentrates — Other | `kg` / `TNE` | Ta/Nb/V/REE ores *(partial)* | **`residual_other`**: Multi-mineral residual basket; flag as proxy only | `one_to_one` (`261790`) |
| `81129200` | Beryllium, chromium, hafnium, rhenium, thallium, cadmium, germanium, vanadium, gallium, indium and niobium (columbium) — Other: Unwrought; waste & scrap; powders | `kg` | **Be, Cr, Hf, Re, Tl, Cd, Ge, V, Ga, In, Nb** | **`multi_metal_basket` (11 metals)**: Never attribute total USD/kg to a single metal; track WCO HS 2022 splits (`8112.61` Cd, etc.) vs. Indian ITC-HS residual | `split_from_prior` (`811292`) |

---

## 3. Mineral Classification & 7-Tier Data-Confidence Framework

### A. UNFC 3-Axis Rules (Strict Adherence)
UNFC evaluates deposits across **three independent axes** — **E** (Economic/Social Viability: `E1–E3`), **F** (Feasibility/Project Status: `F1–F4`), and **G** (Geological Assessment: `G1–G4`):
- **`G1` (Detailed Exploration), `G2` (General Exploration), `G3` (Prospecting), `G4` (Reconnaissance)** measure **geological knowledge/confidence ONLY**.
- **`G1` or `G2` MUST NOT be equated with proved or mineable reserves.** Economically recoverable **Reserves** exist **only** when **both `E1` and `F1`** are also satisfied:
  - **Proved Mineral Reserve (`UNFC 111`):** `E1 + F1 + G1`
  - **Probable Mineral Reserve (`UNFC 121` / `122`):** `E1 + F1 + G2` (or `E1 + F2 + G1`)
  - **Mineral Resources (`211`, `221/222`, `331–334`):** Potentially/intrinsically economic or reconnaissance quantities kept strictly separate from reserves.
- Every stored mineral metric must record: `reporting_standard` (`UNFC-2004` | `USGS-MCS` | `JORC` | `NI-43-101`), `unfc_code` (if applicable), `source_id`, and `reporting_date`.

### B. 7-Tier Data-Confidence Framework

| Tier | Stage | Allowed `claim_type` | Provenance & Gate Rule |
|---:|---|---|---|
| **1** | **Geological Occurrence** | `research_result` / `official_statistic` | Academic/GSI occurrence note; **zero commercial weight**, cannot support Feasibility Lab. |
| **2** | **Exploration-Stage Resource (`G4` / `G3`)** | `official_statistic` / `estimate` | Reconnaissance/prospecting tonnage; **gated** (`insufficient_evidence` for mining CAPEX). |
| **3** | **Measured / Indicated / Inferred Resource (`G1` / `G2` / `G3` without `E1+F1`)** | `official_statistic` / `estimate` | Recorded strictly as **Resource** (never Reserve); requires feasibility study before commercial sizing. |
| **4** | **Economically Recoverable Reserve (`E1 + F1 + G1/G2`, UNFC `111`/`121`/`122`)** | `official_statistic` | Qualified primary reserve; still requires active mining lease/EC/FC verification. |
| **5** | **Operating Mine Production** | `official_statistic` | Actual annual ROM / concentrate output (e.g., IBM annual return / USGS MCS `Prod_YYYY`). |
| **6** | **Refining & Processing Capacity** | `company_claim` / `official_statistic` | Must separate **announced/MoU** vs. **installed nameplate** capacity; queued as `needs_validation`. |
| **7** | **Actual Commercial Output** | `company_claim` / `official_statistic` | Verified sales/dispatch tonnage & grade compliance (`is_illustrative=False`, audited). |

---

## 4. USGS MCS Validation & Proposed Ingestion Mapping

- **Dataset Inspected:** USGS **Mineral Commodity Summaries (MCS)** annual tabular CSVs on ScienceBase (e.g., `MCS2024` / `MCS2025` World Data CSVs).
- **Actual Observed Fields:** `Source` / `Commodity`, `Country` (including `"World Total"` / `"World total"`), `Type` (e.g., mine production vs. refinery production), `Prod_YYYY` (annual production columns), `Reserves` (Appendix C economic reserve criteria), and `Unit_meas` (e.g., `Metric tons`, `Thousand metric tons`, `Kilograms`).
- **Special Missing/Quality Tokens:** `"W"` (withheld proprietary company data), `"XX"` (not applicable), `"NA"` (not available), `"e"` (estimated flag), `"—"` (zero).
- **Ingestion Rule:**
  - Map `"W"`, `"XX"`, `"NA"`, and blanks strictly to **`None` (`NULL`)** — **never convert `"W"` or `"XX"` to `0`**. Preserve raw token in `EvidenceFindingORM.limitations` / `transformation_log`.
  - Normalize `Thousand metric tons` (`* 1000`) and `Kilograms` (`/ 1000`) to metric tonnes while preserving original `Unit_meas` and raw number.
  - **Registry Status Rule:** Classify `src-reg-usgs-mcs` as **`ADAPTER_ONLY`** during planning/build; promote to **`LIVE`** **only after** a real download + PostgreSQL persistence test succeeds cleanly.

---

## 5. Indian & Global Source Audit & Source-to-Field Mapping Matrix

| Source / Authority | Proposed `source_key` | Real Availability & Access Restrictions | Update Frequency | Classification (Until Live Verified) | Exact Usable Fields -> Target Schema Mapping |
|---|---|---|---|---|---|
| **USGS MCS (ScienceBase CSV)** | `src-reg-usgs-mcs` | Free public CSV download (`open_public`); no API key required | Annual (Jan/Feb) | **`ADAPTER_ONLY`** *(promote to `LIVE` only post-PG verification)* | `Commodity` -> `CanonicalEntityORM`; `Country` -> `geography`; `Prod_YYYY` -> `EvidenceFindingORM.value_text` (Tier 5); `Reserves` -> separate `EvidenceFindingORM` (Tier 4, `W`/`XX` -> `NULL`); `Unit_meas` -> `unit`. |
| **IBM — Indian Minerals Yearbook & NMI** | `src-reg-ibm-myb` | Free PDF volumes on `ibm.gov.in` (`open_public`); no machine API; ~12–18 mo publication lag | Annual | `IMPORT_BASED` (`document_parse`) | State-wise `UNFC` `111/121/122` Reserves vs `211–334` Resources -> `EvidenceFindingORM` (`unfc_code`, Tier 3 vs 4); mine production & frequency groups -> Tier 5 `EvidenceFindingORM`. |
| **GSI — National Geoscience Data Repository (NGDR)** | `src-reg-gsi-minerals` | Map visualization open; geospatial/report downloads require user registration + OTP (`restricted_portal`); never bypass auth | Continuous / incremental | `IMPORT_BASED` (`manual_import`) | Deposit lat/lon, state/district, `G4–G1` exploration stage, commodity -> `CanonicalEntityORM` (`facility_cluster`) + Tier 2/3 `EvidenceFindingORM`. |
| **Ministry of Mines / NCMM & KABIL** | `src-reg-minmines-ncmm` | Public PDFs, PIB releases, auction notices (`open_public`); no API | Event-driven / periodic | `IMPORT_BASED` (`document_parse`) | Auctioned block status, NCMM targets, KABIL overseas JV/MoU terms -> `PolicyRegulationORM` + `needs_validation` `EvidenceFindingORM`. |
| **IEA Critical Minerals Data Explorer** | `src-reg-iea-critmin` | Free public web explorer & downloadable Excel/CSV datasets (`open_public`, CC BY 4.0) | Annual (Outlook cycle) | `IMPORT_BASED` (`official_download`) | Technology demand scenarios (STEPS/APS/NZE) by mineral & clean-tech segment -> `claim_type="forecast"` `EvidenceFindingORM` (never mixed with historical stats). |
| **UN Comtrade / Tradestat / DGCI&S** | *(Existing keys)* | Comtrade Preview active (`500 rows/call`, `401` on current key); Tradestat/DGCI&S manual CSV only | Monthly / Annual | `LIVE_PARTIAL` / `IMPORT_BASED` | Existing `TradeObservationORM` pipeline (`hs_code`, `period`, `flow_direction`, `origin_country`, `import_value_usd`, `quantity`, `mirror_reported_usd`). |
| **Listed Miner/Refiner Filings (IREL, Vedanta, Hindalco, HCL, NMDC)** | *(Existing `src-reg-bse-nse`)* | Open public exchange PDFs via `POST /api/v1/ingestion/filings/import` | Quarterly / Annual | `IMPORT_BASED` (`manual_import`) | Announced vs. installed refining capacity, commissioning date, CAPEX -> Tier 6/7 `EvidenceFindingORM` (`claim_type="company_claim"`, `needs_validation`). |

---

## 6. Canonical Graph, Governance & Testing Readiness

- **Canonical Graph Reuse:** Reuse `CanonicalEntityORM` (`hs_code`, `material`, `process_route`, `product`, `facility_cluster`, `policy_instrument`), `EntityAliasORM`, and `MaterialMarketLinkORM` (`supplies_manufacturing`, `processed_by`, `recovers_material`, `substitutes_import`, `regulated_by`, `targets_market`) for `corridor_critical_minerals`. No new entity tables needed initially.
- **API & UI Plan (Reusing Existing Views):** Add `POST /api/v1/agents/critical-minerals/run`, `GET /api/v1/minerals/matrix`, and `POST /api/v1/ingestion/minerals/usgs-sync`; surface results inside existing `/imports`, `/journey`, `/observatory`, `/opportunities`, and `/feasibility` tabs with `is_illustrative` and `insufficient_evidence` gates intact.
- **Acceptance Criteria Before Implementation:** (1) All `W`/`XX` USGS tokens verified `NULL` in unit & PG tests; (2) UNFC `G1–G4` vs `E1+F1` reserves strictly separated; (3) Multi-metal/residual HS codes (`81129200`, `25309099`, `26179000`) carry explicit caveat badges; (4) `76+` existing regression tests remain green. **No new ADR needed** unless a future migration adds dedicated mineral tables.
