# INDUSTRIA INTELLIGENCE — Agent 6 Readiness Assessment & Architecture Plan
## Critical Minerals & Materials Intelligence (India 2035 Horizon)

**Status:** Planning & Readiness Assessment Only (No implementation started)  
**Canonical Alignment:** `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` v1.1 · ADRs 0001–0005 · Milestone 4.6 Acceptance (`1a920fe`)

---

## 1. Executive Assessment & Overlaps with Agents 1, 2, 3, and 9

Agents 1, 2, and 3 currently connect **downstream cell/glass imports (`Agent 1`) -> end-of-life recycling (`Agent 2`) -> domestic cathode/cell manufacturing (`Agent 3`)** via `CanonicalEntityORM`, `ProcessRouteORM`, `MaterialMarketLinkORM`, and `EvidenceFindingORM`. **Missing today is the primary & midstream upstream layer**: India's domestic mineral geology/production, overseas supply concentration (ore/concentrate vs. refined chemical), and midstream refining bottlenecks that govern raw-material security for Agent 3 and virgin-vs-recycled parity for Agent 2.

### Agent Boundary & Overlap Matrix

| Agent | Owns | Agent 6 Consumes / Connects | Boundary Rule (No Duplication) |
|---|---|---|---|
| **Agent 1 (Import Intelligence)** | HS trade flows, China dependency, HHI, CAGR, mirror gaps (`TradeObservationORM`) | Upstream ore/concentrate & refined chemical trade exposure per mineral | Agent 6 **never** duplicates UN Comtrade/Tradestat ingestion; it queries `trade_observations` & `trade_analytics`. |
| **Agent 2 (Advanced Recycling)** | Secondary recovery from black mass, solar PV, e-waste (`ProcessRouteORM` category=`recycling`) | Compares primary refined mineral cost/supply risk vs. secondary recovered `Li2CO3`, `Ni`, `Co`, `Graphite`, `Cu`, `REE` | Agent 6 models **primary extraction & refining**; Agent 2 models **secondary circular recovery**. |
| **Agent 3 (Manufacturing Opportunity)** | Downstream cell/cathode/magnet/wafer manufacturing (`ProcessRouteORM` category=`manufacturing`) | Supplies primary feedstock availability, FEOC/geographic concentration risk, and domestic refining gates | Agent 6 supplies `feeds_material` / `supplies_manufacturing` context; Agent 3 owns downstream product economics. |
| **Agent 9 (Policy & Regulatory)** | Statutory compliance, CBIC tariffs, BIS QCOs, EPR (`PolicyRegulationORM`) | Consumes NCMM (National Critical Mineral Mission), MMDR Act royalties/auctions, KABIL MoUs, BCD exemptions | Policy documents stay in `policy_regulations` via `policy_ingestion.py` (`needs_validation` gate). |

---

## 2. Agent 6 Architecture Plan (Modular Monolith)

Agent 6 (`backend/app/agents/critical_minerals.py`, `AGENT_ID = "critical_minerals"`) reuses the existing SQLAlchemy + Pydantic + FastAPI monolith without introducing new entity tables or separate ingestion pipelines:

1. **Deterministic Supply & Concentration Engine:** Joins `hs_concordance_catalog` + `trade_observations` (Agent 1) with ingested domestic production/reserve findings and global supply concentration (USGS/IEA) to compute import-to-refining dependency and supply-risk flags.
2. **Upstream-to-Downstream Material Graph Integration:** Emits `MaterialMarketLinkORM` edges (`corridor_id="corridor_critical_minerals"`, alongside `corridor_li_ion_lfp`) linking `hs_code` -> `material` (ore/concentrate -> intermediate -> battery/magnet-grade chemical) -> `process_route` (refining/beneficiation) -> `product` (Agent 3 CAM/NdFeB/polysilicon) -> `facility_cluster` (Indian mineral belts & overseas partnerships).
3. **Strict Uncertainty Discipline:** Where Indian commercial reserves, grade, or refining capacity are unverified or exploration-stage (e.g., G3/G4 reconnaissance vs. proved reserves), store `claim_type="estimate"` or `"official_statistic"`, keep unmeasured CAPEX/OPEX/recovery yields `unknown`, and gate unverified opportunities at `insufficient_evidence`.

---

## 3. HS-Code Coverage Matrix (Existing vs. Required Additions)

### A. Existing Catalog Codes Relevant to Agent 6 (17 of 29 current codes)

| Vertical | Existing HS 2022 Codes | Role in Agent 6 | Current PG Status |
|---|---|---|---|
| `li_ion_battery` (5) | `28369100` (Li2CO3), `28252000` (LiOH), `28429090` (LFP/pCAM salts), `25041090` (Natural Graphite), `38011000` (Artificial Graphite) | Midstream battery-grade salts & anode precursors | `LIVE_PARTIAL` (Comtrade `CY2022–24` annual) |
| `critical_minerals` (4) | `28220010` (Cobalt oxides/hydroxides), `28254000` (Nickel oxides/hydroxides), `28273990` (Metal chlorides), `75012000` (Nickel oxide sinters / MHP) | Co & Ni refining intermediates | `LIVE_PARTIAL` (Comtrade `CY2022–24` annual) |
| `copper_alu_silver_ree` (7) | `28053000` (REE metals/Sc/Y), `28469090` (REE compounds excl. Ce), `85051190` (NdFeB magnets), `74031100` (Cu cathodes), `74040012` (Cu scrap), `76011010` (Al unwrought), `71069100` (Ag unwrought) | REE, permanent magnets, Cu/Al/Ag midstream | `LIVE_PARTIAL` (Comtrade `CY2022–24` annual) |
| `solar_pv` (1) | `28046100` (High-purity Silicon `>=99.99%`) | Solar/semiconductor silicon feedstock | `LIVE_PARTIAL` (Comtrade `CY2022–24` annual) |

### B. Proposed New Upstream & Strategic HS Codes to Add to `hs_catalog.py`

| Proposed HS 2022 | Commodity | Mineral / Material | Strategic Gap Filled | Concordance (`2017->2022`) |
|---|---|---|---|---|
| `25309099` / `26179000` | Spodumene / Lithium ores & concentrates (and petalite/lepidolite under `2530.90`) | **Lithium** | Distinguishes raw ore imports for domestic conversion from refined `283691`/`282520` imports | `one_to_one` (note `2530.90` basket caveat) |
| `26050000` | Cobalt ores & concentrates | **Cobalt** | Upstream feedstock for domestic cobalt sulphate refining (`28220010`) | `one_to_one` |
| `26040000` | Nickel ores & concentrates | **Nickel** | Upstream ore vs. `75012000` MHP/matte intermediates | `one_to_one` |
| `81052000` | Cobalt mattes, unwrought cobalt & powders | **Cobalt** | Refined metal/intermediate for superalloys & cathode | `one_to_one` |
| `75021000` | Unwrought nickel (not alloyed) | **Nickel** | Class-1 nickel metal import dependence | `one_to_one` |
| `26030000` | Copper ores & concentrates | **Copper** | Captures India's huge copper concentrate deficit feeding domestic smelters (`74031100`) | `one_to_one` |
| `26122000` / `26179000` | Monazite / Thorium & Rare Earth concentrates | **Rare Earths** | Upstream monazite/REE feedstock for IREL separation | `one_to_one` |
| `28461000` | Cerium compounds | **Rare Earths** | Complements `28469090` (non-cerium REE oxides) for polishing/catalysts | `one_to_one` |
| `28046900` | Metallurgical-grade Silicon (`<99.99%`) | **Silicon** | Upstream MG-Si input for `28046100` polysilicon & Al-Si alloys | `one_to_one` |
| `26110000` / `81011000` | Tungsten ores/concentrates & powders | **Tungsten** | Defence, tooling, and semiconductor target critical mineral | `one_to_one` |
| `81129200` | Unwrought Gallium, Germanium, Indium, Vanadium | **Ga / Ge / In / V** | Semiconductor, PV, and VRFB strategic minor metals (track HS 2022 splits carefully) | `split_from_prior` (`811292` note) |

---

## 4. Proposed Data-Source Registry Additions & Classifications

| Source / Authority | Proposed `source_key` | Domain Coverage | Access Mechanism | Classification | Licensing & Constraints |
|---|---|---|---|---|---|
| **Indian Bureau of Mines (IBM) — Indian Minerals Yearbook** | `src-reg-ibm-myb` | Domestic mineral production, state-wise reserves/resources (NMI), exports/imports | `document_parse` (annual PDF tables) | `IMPORT_BASED` | `open_public` GoI publication; PDF tables only, ~12–18 month lag |
| **Geological Survey of India (GSI) — OCBIS / Baseline Surveys** | `src-reg-gsi-minerals` | G1–G4 exploration blocks, Reasi Li, REE/graphite/PGE belts | `document_parse` / `manual_import` | `IMPORT_BASED` | `restricted_portal` (portal requires registration); never bypass auth |
| **Ministry of Mines / NCMM & KABIL** | `src-reg-minmines-ncmm` | Critical Minerals List (30 minerals), auctioned blocks, KABIL overseas MoUs (Argentina/Australia) | `document_parse` | `IMPORT_BASED` | `open_public` PIB/gazette notices; requires `needs_validation` gate |
| **USGS Mineral Commodity Summaries (MCS)** | `src-reg-usgs-mcs` | Global mine production, global reserves, HHI by country, global price benchmarks | `official_download` (annual CSV/JSON data release on ScienceBase) | `LIVE` (annual bulk CSV) | `open_public` (US Federal public domain); annual cadence |
| **IEA Critical Minerals Data Explorer** | `src-reg-iea-critmin` | Global refining/processing shares, EV/PV mineral demand scenarios | `official_download` / `manual_import` | `IMPORT_BASED` | `open_public` (CC BY 4.0) with attribution |
| **UN Comtrade & Tradestat / DGCI&S** | *(Reuse existing `src-reg-un-comtrade`, `src-reg-tradestat`, `src-reg-dgcis`)* | Bilateral HS flows, unit values, mirror trade | `official_api` / `manual_import` | `LIVE` (Preview) / `IMPORT_BASED` | Existing rate limits & restrictions apply |
| **Listed Miner / Refiner Filings (IREL, Vedanta, Hindalco, NMDC, HCL)** | *(Reuse `src-reg-bse-nse`)* | Domestic smelting/refining capacity, announced CAPEX, commissioning dates | `manual_import` (`company_claim`) | `IMPORT_BASED` | `open_public` exchange PDFs |

---

## 5. Canonical Graph Entity & Relationship Requirements

Reuse existing `CanonicalEntityORM` (`entity_type`), `EntityAliasORM`, and `MaterialMarketLinkORM` (`relationship_type`) — **no new entity types required**:

- **`hs_code`:** One canonical node per strategic upstream/midstream HS code (e.g., `ent-hs-26030000`, `ent-hs-28053000`, `ent-hs-25041090`), aliased across HS 2012/2017/2022 revisions.
- **`material`:** Chemical/mineral stage nodes (e.g., `Spodumene Concentrate`, `Refined Li2CO3`, `Cobalt Sulphate`, `Battery-Grade Spherical Graphite`, `Separated NdPr Oxide`), with `EntityAliasORM` mapping CAS numbers, mineral formulas, and trade synonyms.
- **`process_route`:** Refining/beneficiation steps (`ProcessRouteORM` with `agent_id="critical_minerals"`, `route_category="refining"` or `"extraction"`, explicit `trl_level`, `scale_tier`, mass balance, and `unknown` CAPEX/OPEX where unsourced).
- **`facility_cluster`:** Grounded Indian mineral/refining clusters (e.g., `Odisha Alumina/Nickel Belt`, `Singhbhum Copper Belt`, `Chavara/Odisha Monazite-REE Belt`, `Gujarat/Andhra Refining Port Clusters`) with verified state/district coordinates only when sourced.
- **`policy_instrument`:** NCMM, MMDR Critical Mineral Auctions, BCD Critical Mineral Exemptions, KABIL bilateral agreements.
- **Link Lineage (`MaterialMarketLinkORM`):** `hs_code` / `facility_cluster` --(`supplies_manufacturing` / `processed_by`)--> `process_route` --(`recovers_material` / `substitutes_import`)--> `material` --(`supplies_manufacturing`)--> Agent 3 `product`.

---

## 6. Evidence & Validation Requirements

1. **Reserve vs. Resource Separation:** Never equate UNFC **G4/G3 reconnaissance resources** (e.g., early-stage lithium finds) with proved **G1/G2 mineable reserves**; store exploration stage in `EvidenceFindingORM.limitations` and `claim_type="official_statistic"` vs `"estimate"`.
2. **Purity & Spec Qualification Gates:** Metallurgical/technical-grade intermediates (e.g., `99%` technical Li2CO3, `98%` flake graphite) must not be assumed battery/magnet-grade (`99.5%+` / `99.95%` SPG) without an explicit refining `process_route` node.
3. **Mandatory Audit & Provenance:** Every IBM, USGS, GSI, and company claim must preserve `source_url`, `publication_date`, `retrieved_at`, `content_hash`, and enter as `needs_validation` (`is_illustrative=False` for real ingested records; `[DEMO]` prefix + `is_illustrative=True` for any illustrative placeholder).
4. **Evidence-Gated Scoring:** Reuse existing 9-dimension `scoring.py` (`insufficient_evidence` lock when `>=2` core or `>=3` total dimensions lack sourced data).

---

## 7. API & UI Integration Plan (No New Standalone UI Needed Initially)

- **Backend Routes (extending `backend/app/api/routes.py` cleanly):**
  - `POST /api/v1/agents/critical-minerals/run` — Execute Agent 6 supply & concentration analysis over PostgreSQL trade + mineral findings.
  - `GET /api/v1/minerals/matrix` — Return per-mineral supply balance (domestic production/reserves if sourced, net imports, China/top-3 concentration, USGS global HHI, refining gap, policy levers).
  - `POST /api/v1/ingestion/minerals/usgs-sync` — Download/parse annual USGS MCS public CSVs into `source_records` + `evidence_findings` + `external_sync_runs`.
- **Frontend Views (reuse existing tabs):**
  - `/imports`: Display newly added upstream ore/concentrate HS codes in the existing Strategic Corridor Analytics & HS dropdown.
  - `/journey`: Add `"Critical Minerals -> Refining -> CAM/Magnets"` corridor selector alongside `corridor_li_ion_lfp`.
  - `/observatory`: Surface Agent 6 `critical_minerals` findings, `src-reg-usgs-mcs` / `src-reg-ibm-myb` in External Source Governance Registry, and `needs_validation` review workflow.
  - `/opportunities` & `/feasibility`: Route candidate refining opportunities (e.g., `Spherical Purified Graphite`, `LFP Precursor`, `NdPr Oxide Separation`) through existing `governance.py` and `feasibility.py` without modifying scoring weights or DCF formulas.

---

## 8. Testing, Acceptance Criteria & ADR Assessment

- **Testing & Acceptance Criteria:**
  1. Unit tests verifying HS catalog expansion (`one_to_one` and `split_from_prior` concordance), USGS MCS deterministic CSV parser (preserving missing `"W"` / `"XX"` withheld values as `None`/`unknown`, never `0`), and Agent 6 `MaterialMarketLinkORM` idempotency.
  2. PostgreSQL persistence tests verifying Agent 6 findings, refining `ProcessRouteORM` records, and `AuditEventORM` survival across session restarts and transaction rollback.
  3. Zero regression across Agents 1, 2, 3 (`76+` existing tests), `ruff`, frontend `typecheck`/`lint`/`build`, and live browser checks on `/imports`, `/journey`, `/observatory`, `/opportunities`, `/feasibility`.
- **ADR Requirement:** **No new ADR is required for schema/architecture** because Agent 6 reuses `CanonicalEntityORM`, `ProcessRouteORM`, `MaterialMarketLinkORM`, `ExternalSourceRegistryORM`, and `PolicyRegulationORM`. If an Alembic migration is later added to seed new HS codes or add a `mineral_supply_metrics` table, record **ADR 0006** at implementation time.
