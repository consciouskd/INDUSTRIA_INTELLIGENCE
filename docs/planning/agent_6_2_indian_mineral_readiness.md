# INDUSTRIA INTELLIGENCE — Agent 6.2 Readiness Assessment
## Indian Mineral Intelligence (IBM, NMI, GSI/NGDR, Ministry of Mines/NCMM, KABIL)

**Status:** Pre-Implementation Planning Only (No implementation started; no new tables, duplicate services, or fabricated figures)  
**Canonical Alignment:** `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` v1.1 · ADRs 0001–0005 · Milestones 6.1 & 6.1.1 (`f783ccf`)  
**Assessment Date:** 2026-12-10

---

## 1. Executive Summary & Architectural Alignment

Milestones 6.1 and 6.1.1 established **Agent 6 (`backend/app/agents/critical_minerals.py`)** using live USGS MCS 2025 global data (`493` findings across `14` distinct `TYPE` series in PostgreSQL). However, USGS MCS provides global country-level totals where India domestic figures are often absent, withheld (`W`), or aggregated (`unknown`).

**Milestone 6.2 (Indian Mineral Intelligence)** closes this domestic evidence gap using five authoritative Indian government and PSU sources—**IBM Indian Minerals Yearbook (IMYB)**, **National Mineral Inventory (NMI)**, **GSI National Geoscience Data Repository (NGDR)**, **Ministry of Mines & National Critical Mineral Mission (NCMM)**, and **KABIL (Khanij Bidesh India Limited)**—while reusing existing PostgreSQL tables (`source_records`, `canonical_entities`, `evidence_findings`, `policy_regulations`, `external_source_registry`, `external_sync_runs`, `audit_events`) and existing governance gates (`status="needs_validation"`, `is_illustrative=False`).

---

## 2. Indian Mineral Source-Readiness Matrix

> **Classification Rule:** All five Indian sources are classified as **`IMPORT_BASED`** (`document_parse` or `manual_import`) during readiness planning. None offers a keyless machine-readable JSON REST API for bulk mineral tables. No source may be marked `LIVE_VERIFIED` until real ingested records are verified in PostgreSQL.

| # | Source & Authority | Official Access URL | Accessible Data & Format | Latest Pub Date & Reporting Period | Update Frequency | Mineral & Geographic Coverage | Fields & Units Available | Access Restrictions & Licensing | Proposed Ingestion Method | Registry Status |
|---|---|---|---|---|---|---|---|---|---|---|
| **1** | **IBM Indian Minerals Yearbook (IMYB)** *(Indian Bureau of Mines, Ministry of Mines)* | `https://ibm.gov.in/` (Publications $\rightarrow$ Indian Minerals Yearbook) | Free downloadable PDF volumes: Vol. I (General Reviews), Vol. II (Metals & Alloys), Vol. III (Mineral Reviews — mineral chapters) | **IMYB 2024 (63rd Edition)** covering **FY 2023–24** (~12–18 month publication lag) | Annual | Major & strategic minerals across Indian states (Bauxite/Al, Copper, Graphite, Lithium/pegmatite notes, Manganese, Nickel, REE/Monazite, Silver, Tungsten, Quartz/Silica) | State-wise UNFC reserves/resources, mine counts, ROM/concentrate production (`tonnes`, `000 tonnes`, `kg` for Ag), grade bands, captive vs. non-captive, trade/consumption notes | `open_public` PDFs; no machine API; copyright notice requires attribution & bounded excerpts (`evidence_excerpt_or_location`) | `document_parse` (structured chapter PDF table parser / verified CSV extraction with page & table citation) | `IMPORT_BASED` |
| **2** | **National Mineral Inventory (NMI)** *(Indian Bureau of Mines, Ministry of Mines)* | `https://ibm.gov.in/` (NMI Publications & UNFC Inventory Summaries) | Quinquennial summary PDFs & IMYB General Review UNFC tables | **NMI as on 01.04.2020** (succeeding 01.04.2015 baseline; interim updates via IMYB) | Quinquennial (every 5 years) | 70+ major/minor minerals across all Indian states & UTs, split by **Freehold** vs. **Leasehold** | Exact UNFC 3-axis codes (`111`, `121`, `122`, `211`, `221`, `222`, `331`, `332`, `333`, `334`), tonnes / thousand tonnes / million tonnes, grade/end-use class | `open_public` official publications; no bulk API | `document_parse` / curated structured CSV import preserving exact `as_on_date` (`2020-04-01` / `2015-04-01`) & UNFC code | `IMPORT_BASED` |
| **3** | **GSI / National Geoscience Data Repository (NGDR)** *(Geological Survey of India & BISAG-N)* | `https://ngdr.gsi.gov.in/` | Open map visualization; downloadable MERT-standardized exploration reports (PDF), geochemical/geophysical/GIS layers (Shapefile/GeoTIFF) **after registration** | Continuous / incremental upload of GSI Field Season & NMET exploration reports | Continuous / event-driven | Pan-India mineral belts & auction-eligible blocks (incl. G4–G2 critical mineral blocks: Li, REE, Ni-Cu-PGE, Graphite, W, V, Potash) | Deposit/block name, state/district, coordinates, UNFC **G-stage (`G4`–`G1`)**, host rock, mineralized zone length/width, assay grade (`ppm`, `%`), inferred/indicated tonnage | `restricted_portal`: **User registration + OTP login mandatory** for downloads; automated scraping or auth bypass **strictly prohibited** | `manual_import` (user-downloaded MERT/GSI exploration summary reports uploaded via governed parser/importer) | `IMPORT_BASED` |
| **4** | **Ministry of Mines & National Critical Mineral Mission (NCMM)** | `https://mines.gov.in/`, `https://ncmm.jnarddc.gov.in/` (NCMM recycling/incentives), `https://pib.gov.in/` | NCMM Mission Document PDF, e-auction NIT/tranche results (Tranches I–IV+), MMDR Amendment Act notifications, JNARDDC NCMM incentive manuals | **NCMM 7-year framework (FY 2024–25 to FY 2030–31)**; auction tranches ongoing (2023–2026) | Event-driven / periodic | 24/30 notified Indian Critical & Strategic Minerals; state-wise Composite Licence (CL) & Mining Lease (ML) blocks; ₹16,300 Cr NCMM outlay + ₹1,500 Cr recycling incentive | Block name, state, mineral(s), licence type (`ML` vs `CL`), exploration stage at auction (`G2`/`G3`/`G4`), auction status/preferred bidder, policy incentives & deadlines | `open_public` PDFs & PIB releases; portal logins on `ncmm.jnarddc.gov.in` are transactional (`restricted_portal`) | Reuse existing `policy_ingestion.py` (`POST /api/v1/ingestion/policy/parse`) + `PolicyRegulationORM` (`needs_validation` gate) | `IMPORT_BASED` |
| **5** | **KABIL (Khanij Bidesh India Ltd.)** *(JV of NALCO, HCL & MECL)* | `https://kabilindia.in/`, `https://mines.gov.in/`, `https://pib.gov.in/` | Official press releases, annual reports/MoU announcements, PIB dispatches on overseas asset acquisitions (e.g., Catamarca Argentina lithium brine blocks; Australia/Chile engagements) | Event-driven announcements (2024–2026; e.g., Jan 2024 Catamarca Argentina agreement) | Event-driven / annual | Overseas **Lithium** (Argentina, Australia), **Cobalt** & **Critical Minerals** supply partnerships | Partner country/entity, block/concession count & area (`hectares`/`sq km`), equity/offtake structure, exploration commitment (`INR crore` / `USD`), project stage (exploration vs. production) | `open_public` disclosures; commercial/financial projections inside MoUs are **unverified** unless backed by feasibility studies | Reuse `policy_ingestion.py` or corporate filing importer (`POST /api/v1/ingestion/filings/import`) with `claim_type="company_claim"` / `"official_statistic"` | `IMPORT_BASED` |

---

## 3. Analytical Separation & Standard Harmonization Rules

### 3.1 Mandatory 8-Stage Evidence Separation
Agent 6.2 **must never collapse** distinct stages of the mineral value chain into a single "supply" number. Every `EvidenceFindingORM` must carry an explicit `category`, `claim_type`, and stage tag:

| Stage | Description | Allowed `category` | Allowed `claim_type` | Gate / Restriction |
|---|---|---|---|---|
| **1. Geological Occurrence** | Mineralization noted in field mapping / academic survey without tonnage | `indian_mineral_occurrence` | `official_statistic` / `research_result` | Zero commercial weight; cannot enter Feasibility Lab |
| **2. Exploration Resources (`G4` / `G3`)** | GSI/MECL/NMET reconnaissance (`G4`, UNFC `334`) or prospecting (`G3`, UNFC `333`) | `indian_mineral_resource` | `official_statistic` / `estimate` | Explicitly flagged `exploration_stage_only`; gated (`insufficient_evidence` for mining CAPEX) |
| **3. Classified Mineral Resources (`G1` / `G2` without `E1+F1`)** | UNFC `211`, `221`, `222`, `331`, `332` — **Remaining Resources** in NMI/IMYB | `indian_mineral_resource` | `official_statistic` | **Never** summed into or labeled as Reserves |
| **4. Economically Recoverable Reserves (`E1 + F1 + G1/G2`)** | UNFC `111` (Proved), `121` / `122` (Probable) in NMI/IMYB | `indian_mineral_reserve` | `official_statistic` | Qualified primary reserve; still requires active mining lease (`ML`) & EC/FC check |
| **5. Actual Mine Production** | IBM/IMYB annual reported ROM or concentrate production (`FY YYYY-YY`) | `indian_mine_production` | `official_statistic` | Must preserve FY period (`FY24`) & ore vs. metal-content basis |
| **6. Installed Processing Capacity** | Existing operational smelter/refinery nameplate capacity (e.g. HCL copper, NALCO/Hindalco alumina/Al) | `indian_processing_capacity` | `official_statistic` / `company_claim` | Separated from ROM mining; must cite facility/company source |
| **7. Announced Capacity** | MoU / NCMM / greenfield refinery or CL-auction target capacity not yet commissioned | `indian_announced_capacity` | `company_claim` / `forecast` | **Never** treated as current domestic supply; requires `needs_validation` |
| **8. Actual Commercial Output** | Verified refined metal/chemical output & dispatch (IBM Vol. II / PSU annual reports) | `indian_commercial_output` | `official_statistic` / `company_claim` | Audited output; distinct from nameplate capacity |

### 3.2 UNFC-2004 (India) vs. USGS MCS Appendix C (Global) — Do Not Mix Silently
1. **Calendar Basis:** USGS MCS reports **Calendar Year (`CY2023`, `CY2024`)**; IBM IMYB reports **Indian Fiscal Year (`FY2023-24`, Apr–Mar)** and NMI reports **point-in-time (`01.04.2020`)**. Comparisons must display period tags explicitly and never subtract `FY` from `CY` without flagging fiscal-year offset.
2. **Reserve Definition:** USGS MCS `Reserves` reflects *economically extractable quantities under current prices/technology (Appendix C)* on a **contained-metal** basis (e.g., `Li content`, `Cu content`). Indian UNFC `111/121/122` in NMI/IMYB is frequently reported in **ore/mineral tonnes at cut-off grade** (e.g., `Bauxite ore`, `Copper ore`, `Graphite ore`) rather than 100% pure metal content! Agent 6.2 **must record `basis` (`ore_tonnes` vs. `contained_metal_tonnes`)** in `unit` / `limitations` and **never** divide ore tonnes by global metal tonnes.
3. **Atomic / Prescribed Minerals:** Monazite/Thorium-bearing beach-sand REE in India falls under **Atomic Energy Act / DAE** regulations (IREL India Ltd.); never model restricted atomic minerals as open private mining capacity.

---

## 4. Mineral-by-Mineral Domestic Data Coverage Matrix

| Strategic Mineral | IBM IMYB (FY) | NMI (UNFC `01.04.2020`) | GSI / NGDR (`G4–G1`) | Ministry of Mines / NCMM | KABIL Overseas | Current USGS MCS 6.1.1 India Status | Key Evidence Gap |
|---|---|---|---|---|---|---|---|
| **Lithium** | Minor/narrative review; no commercial mine production | Pegmatite/lepidolite notes; check latest interim NMI update | **Primary:** `G3`/`G2` Reasi (J&K), Korba (CG) exploration blocks | NCMM critical mineral; CL/ML auction tranches | **Primary:** Catamarca (Argentina) brine exploration JV | `unknown` (`0` rows for India) | No `E1+F1` reserves or commercial production in India yet |
| **Cobalt** | Vol. II/III import & secondary/slag recovery notes | Limited / zero primary `111` reserves | Co-associated Cu/Ni/laterite occurrences (`G4`/`G3`) | NCMM critical mineral; recycling incentives | Mandate includes overseas Co acquisition | `unknown` (`0` rows for India) | Entirely import-dependent for primary Co; recycling/refining key |
| **Nickel** | Sukinda (Odisha) chromite overburden & Cu-slime byproduct notes | UNFC resources (mostly `2xx`/`3xx` in Odisha laterites) | Odisha/Jharkhand/Nagaland Ni-PGE blocks (`G4`/`G3`) | NCMM critical mineral auction blocks | Overseas scouting | `unknown` (`0` rows for India) | No primary Class 1 nickel mine production |
| **Natural Graphite** | **High:** State-wise production (Odisha, Jharkhand, TN, Arunachal) | **High:** UNFC `111–334` ore/ROM reserves & resources | **High:** Arunachal, Odisha, Jharkhand `G3`/`G2` blocks | NCMM critical mineral; graphite auction blocks | Not primary focus | Missing in USGS 6.1.1 *(name mismatch)* | Ore tonnes vs. fixed-carbon % flake grade & spherical purification |
| **Rare Earths (REE)** | Monazite / beach-sand mineral reviews (DAE/IREL constraints) | Monazite resource estimates (coastal placers; prescribed) | Rajasthan/Gujarat/AP hard-rock & carbonatite REE (`G4`/`G3`) | NCMM + DAE/IREL oversight (`restricted_atomic`) | Overseas REE scouting | `420 t` (`2023` mine prod), `6.9M t` reserves | Separation of monazite (prescribed) vs. hard-rock NdPr oxides |
| **Copper** | **High:** Ore prod (HCL: MP, Rajasthan, Jharkhand) + Vol. II smelter/cathode | **High:** UNFC `111–334` copper ore & metal content | Basemetal Cu exploration blocks (`G3`/`G2`) | Critical mineral list; CL/ML auctions | Overseas Cu/Co scouting | Mine `27k t` / `30k t` est; Refinery `509k t` / `510k t` est | Concentrates import gap vs. domestic smelter/refinery utilization |
| **Aluminium / Bauxite** | **High:** State-wise Bauxite prod + Vol. II Alumina/Al smelters | **High:** UNFC `111–334` Bauxite reserves/resources | East Coast / Deccan bauxite exploration | Strategic mineral policy; green Al decarbonisation | NALCO parent JV | Smelter `4.1M t` (`2023`) / `4.2M t` (`2024e`); `cap` `unknown` for India | Bauxite (ore) vs. Smelter Al (metal) & installed PSU/private capacity |
| **Silicon / Quartz** | **High:** Quartz/Quartzite/Silica sand prod + Vol. II Ferro-silicon | **High:** UNFC Quartz & Quartzite reserves/resources | Silica/quartzite belts (`G4`/`G3`) | Solar polysilicon / semiconductor supply-chain policy | Not primary focus | Ferrosilicon `59k t` (`2023`/`2024e`); Silicon metal `unknown` | Metallurgical quartz (`SiO2`) vs. `>=99.99%` polysilicon (`28046100`) |
| **Silver** | **High:** Byproduct Ag recovery (Hindustan Zinc, HCL) | **High:** UNFC Ag ore & metal reserves/resources | Pb-Zn-Ag belts (Rajasthan, AP) | Strategic industrial metal (PV paste) | Not primary focus | `780 t` (`2023`) / `800 t` (`2024e`); reserves `8,000 t` | Primary vs. Pb-Zn byproduct refining output |
| **Tungsten** | Historical/minor notes; negligible domestic mine output | UNFC `2xx`/`3xx` resources (Rajasthan, Maharashtra, WB) | Degana / Balda / Agargaon `G3`/`G2` blocks | NCMM critical mineral auction blocks | Overseas scouting | `unknown` (`0` rows for India) | No active commercial mine production |
| **Vanadium** | Alumina-sludge & Ti-magnetite slag recovery notes | UNFC resources in Ti-magnetite / bauxite sludge | Arunachal / Karnataka / Odisha `G4`/`G3` blocks | NCMM critical mineral auction blocks | Not primary focus | `unknown` (`0` rows for India) | Primary resource vs. alumina-refinery byproduct recovery |
| **Manganese** | **High:** MOIL & state-wise Mn ore prod + ferro-alloy notes | **High:** UNFC `111–334` Mn ore reserves/resources | MP/Maharashtra/Odisha/Karnataka blocks | Steel & Li-ion (`LMFP`/`NMC`) battery precursor relevance | Not primary focus | `3.4M t` (`2023`) / `3.4M t` (`2024e`); reserves `34M t` | Metallurgical ore vs. high-purity manganese sulphate (`HPMSM`) |

---

## 5. Source-to-Field Mapping (Reusing Canonical PostgreSQL Tables)

**Zero new database tables are required.** Every Indian mineral record maps cleanly onto existing ORM models in `backend/app/models/entities.py`:

| Source Field / Concept | Target Table | Target Column / Field | Mapping & Governance Rule |
|---|---|---|---|
| Source metadata (IMYB 2024, NMI 2020, NGDR report, NCMM PDF, KABIL release) | `source_records` | `source_id`, `publisher`, `canonical_url`, `publication_date`, `retrieved_at`, `content_hash`, `license_classification`, `is_illustrative=False` | Mandatory SHA-256 hash; never mark `api_verified` for PDFs/manual imports |
| Mineral & Indian state/deposit entities | `canonical_entities` + `entity_aliases` | `entity_id` (`ent-mat-usgs-<slug>` reused; `ent-cluster-ind-<state>-<block>`), `entity_type` (`material` / `facility_cluster`) | Reuse existing `ent-mat-usgs-*` IDs so USGS, IBM, and Agent 1–3 join on the same canonical node |
| Tonnage, grade, production, capacity, or investment figure | `evidence_findings` | `category` (8-stage values in §3.1), `claim_type`, `value_text`, `unit` (incl. `ore_tonnes` vs `contained_metal_tonnes`), `period` (`FY2023-24`, `as_on_2020-04-01`), `geography` (`India` / `India — Odisha`), `evidence_excerpt_or_location` (UNFC code, page/table ref), `status="needs_validation"` | `W`/`NA`/missing stays `NULL`; human review required before `"validated"` |
| NCMM targets, MMDR auction rules, DAE atomic restrictions | `policy_regulations` | `regulation_id`, `authority`, `document_type`, `publication_date`, `obligations_json`, `affected_hs_codes_json`, `status="needs_validation"` | Handled by existing `policy_ingestion.py` service |
| Ingestion run audit & registry status | `external_source_registry` + `external_sync_runs` + `audit_events` | `source_key`, `records_fetched`, `findings_upserted`, `duplicates_skipped`, `notes` | Full provenance & idempotent upsert |

---

## 6. Cross-Agent Integration Plan

1. **Agent 1 (`import_intelligence`):** `MineralSupplyMatrixItem` already links mineral slugs to Indian HS codes (`MINERAL_TO_HS_CODES`). Agent 6.2 enriches this with domestic `E1+F1` reserves vs. `G2–G4` resources vs. `FY` mine production, showing *why* India imports `28369100` / `28220010` / `75021000` despite domestic geological occurrences.
2. **Agent 2 (`advanced_recycling`):** Connects NCMM's ₹1,500 Cr recycling incentive and domestic primary-supply gaps (zero primary Li/Co/Ni reserves) directly to secondary black-mass & EoL PV recovery routes via `MaterialMarketLinkORM`.
3. **Agent 3 (`manufacturing_opportunity`):** Prevents Agent 3 or Opportunity Explorer from assuming domestic raw material availability based on `G4`/`G3` announcements (e.g., Reasi Li) — enforcing `insufficient_evidence` until `ML` + `E1+F1` + refining capacity exist.
4. **Agent 6.1/6.1.1 (USGS MCS):** Displays India IBM/NMI UNFC data **side-by-side** with USGS MCS global `TYPE` series without overwriting USGS rows (`source_id` & `period` remain distinct).
5. **Agent 9 (`policy_ingestion`):** All NCMM/MMDR/KABIL policy obligations flow through `PolicyRegulationORM` with human validation gates.

---

## 7. Proposed Phased Ingestion Sequence

- **Milestone 6.2A — Registry, UNFC Schema Guardrails & IBM NMI/IMYB Structured Ingestion:**
  - Seed `src-reg-ibm-myb`, `src-reg-ibm-nmi`, `src-reg-gsi-ngdr`, `src-reg-minmines-ncmm`, and `src-reg-kabil` in `source_registry.py`.
  - Build a deterministic, idempotent structured CSV/JSON importer (`POST /api/v1/ingestion/minerals/india-import`) for IBM IMYB (`FY2023-24`) & NMI (`01.04.2020`) data extracted from official IBM PDFs, enforcing the 8-stage `category` taxonomy, UNFC `E/F/G` validation, and `ore_tonnes` vs `contained_metal_tonnes` basis tags.
- **Milestone 6.2B — NCMM, Auction & KABIL Governance Integration:**
  - Ingest NCMM mission targets, critical mineral auction block statuses (`CL` vs `ML`, `G2/G3/G4`), and KABIL overseas partnership disclosures via `policy_ingestion.py` & `filings/import`, gated at `status="needs_validation"`.
- **Milestone 6.2C — GSI/NGDR Manual MERT Importer & Observatory Cross-Check UI:**
  - Support manual upload/import of user-downloaded NGDR exploration summaries (`manual_import`, zero auth bypass) and expose a side-by-side **India Domestic vs. Global USGS Supply Dossier** drawer/tab on `/observatory` and `/journey`.

---

## 8. Data-Quality, Validation & Acceptance Criteria

### Data-Quality Rules
1. Reject any NMI/IMYB ingestion row that labels `211–334` UNFC codes as `indian_mineral_reserve` (must be `indian_mineral_resource`).
2. Reject or flag any comparison that divides `ore_tonnes` by `contained_metal_tonnes` without a documented grade/conversion factor.
3. Keep missing, withheld, or unreported values strictly `NULL` (never `0`).
4. Require `source_url`, `publication_date`, `retrieved_at`, `content_hash`, and `evidence_excerpt_or_location` (exact PDF volume, page, table, or UNFC code) on every finding.
5. Keep all newly ingested Indian findings at `status="needs_validation"` until reviewed via `POST /api/v1/findings/{finding_id}/review`.

### Acceptance Criteria for Future Milestone 6.2 Implementation
1. All 5 Indian sources registered in `external_source_registry` with accurate `access_mechanism` (`document_parse` / `manual_import`) and `IMPORT_BASED` status until verified.
2. Idempotent re-ingestion produces `0` duplicate findings and preserves historical `FY` / `as_on_date` snapshots.
3. API & UI visibly separate **Reserves (`111/121/122`)**, **Resources (`211–334`)**, **Mine Production (`FY`)**, **Installed vs. Announced Capacity**, and **USGS Global `TYPE` Series (`CY`)**.
4. Automated backend tests verify UNFC classification guards, `NULL` preservation, fiscal-vs-calendar separation, and zero regression on existing Agents 1–3, 6.1/6.1.1, Governance, and Feasibility Lab (`78+` tests passing).

---

## 9. ADR Assessment
**No new ADR is required at this stage.** All 5 sources, 8 mineral stages, UNFC classification metadata, and NCMM/KABIL policy records reuse the existing modular monolith tables (`source_records`, `canonical_entities`, `evidence_findings`, `policy_regulations`, `external_source_registry`, `external_sync_runs`) established under ADRs 0001–0005. An ADR would only be needed if a future milestone introduces PostGIS spatial geometry columns for NGDR mineral-belt polygons.
