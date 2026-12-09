# INDUSTRIA INTELLIGENCE — Milestone 4.6 Data Quality, External Source Validation & Intelligence Readiness Audit

**Audit Date:** 2026-12-10  
**Scope:** Milestone 4.5 External Data Intelligence Upgrade (`5eeb61c`) across `backend/`, `frontend/`, `external_source_registry`, `hs_concordance_catalog`, `trade_observations`, `evidence_findings`, `source_records`, and `policy_regulations` on live PostgreSQL (`industria_postgres`).  
**Mode:** Read-only validation and audit (zero agent expansion, zero financial assumption changes, zero destructive DB edits).

---

## 1. Executive Summary

Milestone 4.5 successfully established the **governance, persistence, normalization, and UI scaffolding** for multi-source industrial intelligence (12 registered connectors in `external_source_registry`, 29 strategic HS 2022 corridors with HS 2012/2017 concordance in `hs_concordance_catalog`, deterministic analytics in `trade_analytics.py`, and audited policy parsing in `policy_ingestion.py`).

However, **live external data depth is currently narrow and not yet broad enough to launch Agents 4, 6, or 9 on live evidence alone**:
- **5 of 29 strategic HS codes (`17.2%`)** have trade observations (`28252000`, `28369100`, `70071900`, `85076000`, `85414300`); **24 of 29 (`82.8%`) have zero observations**.
- **0 export rows, 0 monthly (`YYYYMM`) rows, and 0 non-China named partner rows** exist in PostgreSQL (`25` total `trade_observations`: `10` live `CY2024` UN Comtrade imports + `15` illustrative `FY25`/`FY26-H1` imports). Consequently, **Trade Balance**, **RCA**, and **Mirror Discrepancy** cannot be computed (`unknown` / `n/a`), and **HHI** is constrained to `lower_bound_china_vs_row`.
- **10 of 12 registered connectors** remain at `last_sync_status = "never_run"`.
- **84.6% of `evidence_findings` (22 of 26)** remain `is_illustrative = True`; only **4 live findings (`import_intelligence`)** exist, and **0 live findings** exist for recycling, manufacturing, or policy.
- **3 analytical/pipeline bugs** were identified during independent validation: (1) lexicographical `latest_period` sorting puts `"FY26-H1"` (illustrative, missing tonnes) ahead of `"CY2024"` (live, has `kg`), masking live unit values (`$/t`); (2) `_extract_period_year("FY26-H1")` maps half-year `FY26-H1` to full year `2026`, distorting multi-year CAGR across `CY2024..FY26-H1`; and (3) the 10 pre-Milestone-4.5 live `CY2024` UN Comtrade rows have `quantity` in `kg` but `normalized_qty_tonnes = NULL`, `unit_value_usd_per_t = NULL`, `fx_rate_used = NULL`, and `import_value_inr_crore = NULL`.

---

## 2. Source-by-Source Integration Status

Status taxonomy: `LIVE_VERIFIED` | `LIVE_PARTIAL` | `IMPORT_BASED` | `ADAPTER_ONLY` | `ILLUSTRATIVE` | `FAILED` | `NOT_AVAILABLE`.

| Source / Authority | Registry Key | Status | Live Tested & Receiving? | Persisted in PG | Latest Date / Period | Historical Coverage | Records Ingested (PG) | Auth / Rate Limit / Pagination | Failure Logging & Recovery | Licensing & Access Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| **UN Comtrade API v1** | `src-reg-un-comtrade` | `LIVE_PARTIAL` | Yes (tested `CY2024` via `UN_COMTRADE_SUBSCRIPTION_KEY`, `Ocp-Apim-Subscription-Key`) | Yes (`10` live rows + `1` sync summary) | `CY2024` (last sync `2026-12-09`) | Annual `CY2024` only in DB (monthly `C/M/HS` & export `M,X` unit-tested, not run live across 29 HS) | `10` live `trade_observations` across 5 HS codes | Auth active (`free_key_required`), 1 req/s, 500/day limiter, 429 retry, partition/truncation warnings, Public Preview fallback | Logged via `ExternalSyncRunORM` & `warnings`; key redacted from logs/responses | Free subscription key required for 100k rows/call; Preview capped at 500 rows/call |
| **India Tradestat (DoC)** | `src-reg-tradestat` | `IMPORT_BASED` | No automated live pull (`manual_import`) | `0` CSV-imported rows (`never_run`) | None | None in DB | `0` | CSV/Excel upload via `POST /api/v1/trade/import-csv` (`tradestat_dgcis.py`, unit-tested) | Logged on import via `ExternalSyncRunORM`; transactional rollback on malformed rows | `restricted_portal` — interactive web UI only; automated scraping prohibited |
| **DGCI&S Portal** | `src-reg-dgcis` | `IMPORT_BASED` | No automated live pull (`manual_import`) | `0` rows (`never_run`) | None | None in DB | `0` | Shared CSV importer (`POST /api/v1/trade/import-csv`) | Same as Tradestat | `restricted_portal` — authenticated per-record fee portal |
| **RBI / FBIL FX Rates** | `src-reg-rbi-fx` | `ILLUSTRATIVE` / Reference Map | No live fetch (`never_run`); hardcoded `PERIOD_FX_RATES` (`CY2022–FY26-H1`) | Referenced in `normalization.py` only (`fx_rate_used` null on existing live rows) | `FY26-H1` (static table) | `CY2022–FY26-H1` | `0` dynamic sync rows | `official_download` declared; no HTTP fetcher implemented | N/A | `open_public` reference rates |
| **OpenAlex** | `src-reg-openalex` | `ADAPTER_ONLY` | Unit-tested with mock HTTP (`never_run` in live PG) | `0` live OpenAlex findings (`2` placeholder `research_placeholder` sources) | None live | None live in PG | `0` live (`cursor_state` unused) | Cursor pagination + `from_updated_date` + DOI dedup implemented; `OPENALEX_API_KEY` missing (polite pool optional) | `ExternalSyncRunORM` logging + non-fatal warning fallback | `open_public` (CC0 metadata) |
| **EPO OPS / USPTO PatentsView** | `src-reg-epo-ops` | `ADAPTER_ONLY` | Unit-tested with mocked httpx (`never_run` in live PG) | `0` live patent rows | None live | None live in PG | `0` | `EPO_OPS_KEY` missing; adapter skips gracefully when key absent | Logged as skipped/warning in sync run | `free_key_required` (EPO OAuth / PatentsView key) |
| **BSE / NSE / MCA Disclosures** | `src-reg-bse-nse` | `IMPORT_BASED` / `ADAPTER_ONLY` | Endpoint unit-tested (`never_run` in live PG) | `0` live rows (`1` `plant_disclosure_placeholder`) | None live | None live in PG | `0` live | `POST /api/v1/ingestion/filings/import` (`manual_import`) | SHA-256 hash + `needs_validation` | `open_public` corporate PDFs; manual import avoids portal scraping |
| **CPCB (Battery & E-Waste EPR)** | `src-reg-cpcb-epr` | `IMPORT_BASED` (`document_parse`) | Baseline seeded; parser tested (`never_run` live sync) | `2` rows (`reg-cpcb-bwmr-2022`, `reg-cpcb-ewaste-2022`) | `2023-04-01` | 2022–2023 baseline rules | `2` `policy_regulations` | No public REST API; portal OTP/CAPTCHA-gated | SHA-256 hash + `needs_validation` for parsed docs | `restricted_portal` (OTP/CAPTCHA); never bypass |
| **MNRE (ALMM)** | `src-reg-mnre-almm` | `IMPORT_BASED` (`document_parse`) | Baseline seeded (`never_run` live sync) | `1` row (`reg-mnre-almm-list`) | `2024-04-01` | 2024 reference | `1` `policy_regulations` | PDF/Excel ministerial circulars; no API | SHA-256 hash + `needs_validation` | `open_public` |
| **MHI (PLI ACC)** | `src-reg-mhi-pli-acc` | `IMPORT_BASED` (`document_parse`) | Baseline seeded (`never_run` live sync) | `1` row (`reg-mhi-pli-acc`) | `2021-06-09` | 2021 reference | `1` `policy_regulations` | Gazette notifications only; no API | SHA-256 hash + `needs_validation` | `open_public` |
| **CBIC (Customs Tariffs)** | `src-reg-cbic-tariff` | `IMPORT_BASED` (`document_parse`) | Baseline seeded + parser unit-tested (`never_run` live sync) | `1` row (`reg-cbic-critical-minerals-bcd`, status `needs_validation`) | `2024-07-23` | FY24-25 Union Budget baseline | `1` `policy_regulations` | PDF notifications only; no API | SHA-256 hash + `needs_validation` | `open_public` |
| **BIS (QCOs)** | `src-reg-bis-qco` | `IMPORT_BASED` (`document_parse`) | Parser tested (`completed` sync summary from test run; live portal not polled) | `1` row (`reg-bis-qco-cells-pv`) | `2024-01-01` | 2024 reference | `1` `policy_regulations` | Gazette PDFs / CRS portal; no open API | SHA-256 hash + `needs_validation` | `open_public` |

---

## 3. Actual Database Record Counts (Live PostgreSQL)

Queried directly from `industria_postgres` (`public` schema, 21 tables):

| Table | Row Count | Notes |
|---|---:|---|
| `hs_concordance_catalog` | **29** | All 29 strategic HS 2022 corridors seeded across 5 verticals |
| `external_source_registry` | **12** | 10 `never_run`, 2 `completed` (`src-reg-un-comtrade`, `src-reg-bis-qco`) |
| `external_sync_runs` | **0** | Empty (only test runs executed so far, cleaned up by pytest teardown) |
| `trade_observations` | **25** | `10` live (`is_illustrative=False`, `CY2024`), `15` illustrative (`FY25`, `FY26-H1`) |
| `evidence_findings` | **26** | `22` illustrative (`84.6%`), `4` live (`15.4%`); `23` `needs_validation`, `3` `validated` |
| `source_records` | **21** | `20` `fresh`, `1` `stale_data`; `0` missing `content_hash` |
| `policy_regulations` | **6** | CPCB (2), MNRE (1), MHI (1), CBIC (1), BIS (1); `5` `validated`, `1` `needs_validation` |
| `canonical_entities` | **18** | Core materials/technologies/entities |
| `entity_aliases` | **36** | Entity resolution aliases |
| `opportunities` | **7** | `2` scored, `5` gated (`insufficient_evidence`) |
| `opportunity_scores` | **7** | Baseline scores persisted |
| `process_routes` | **8** | Recycling & manufacturing process benchmarks |
| `material_market_links` | **13** | Agent 1 → 2 → 3 chain links |
| `financial_scenarios` | **5** | Feasibility Lab persisted scenarios |
| `agent_runs` | **123** | Includes integration/API test runs |
| `audit_events` | **147** | Governance & review audit history |
| `research_notes` / `pinned_evidence` / `compare_selections` / `research_history` | **0** | Clean workspace state |
| `alembic_version` | **1** | Head at `0006_external_data_intel` |

---

## 4. HS-Code Coverage Matrix (All 29 Strategic HS 2022 Codes)

| HS 2022 | Vertical | Commodity | HS 2017 -> 2022 Split | Live Rows | Illus. Rows | Periods Covered | Flows | Coverage Verdict |
|---|---|---|---|---:|---:|---|---|---|
| `25041090` | `li_ion_battery` | Natural Graphite | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `28252000` | `li_ion_battery` | Lithium Oxide & Hydroxide | `one_to_one` | 2 | 2 | `CY2024`, `FY26-H1` | `import` | Partial (Import only, no export/monthly) |
| `28369100` | `li_ion_battery` | Lithium Carbonates | `one_to_one` | 2 | 2 | `CY2024`, `FY26-H1` | `import` | Partial (Import only, no export/monthly) |
| `28429090` | `li_ion_battery` | LFP Cathode Precursors (NEC) | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `38011000` | `li_ion_battery` | Artificial Graphite | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `85076000` | `li_ion_battery` | Li-ion Cells & Packs | `one_to_one` | 2 | 5 | `CY2024`, `FY25`, `FY26-H1` | `import` | Partial (Import only, no export/monthly) |
| `85079090` | `li_ion_battery` | Separators & Electrodes | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `85491100` | `li_ion_battery` | Spent Cells & Battery Waste | `split_from_prior` (`854810`) | 0 | 0 | None | — | **GAP (No Data)** |
| `85491300` | `li_ion_battery` | Sorted Li-ion Scrap & Black Mass | `new_in_hs2022` (`854810`) | 0 | 0 | None | — | **GAP (No Data)** |
| `28046100` | `solar_pv` | Solar-Grade Silicon | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `39201099` | `solar_pv` | PV Encapsulant Film | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `70071900` | `solar_pv` | Tempered Low-Iron Solar Glass | `one_to_one` | 2 | 2 | `CY2024`, `FY26-H1` | `import` | Partial (Import only, no export/monthly) |
| `85414200` | `solar_pv` | Solar PV Cells (Unassembled) | `split_from_prior` (`854140`) | 0 | 0 | None | — | **GAP (No Data)** |
| `85414300` | `solar_pv` | Solar PV Modules (Assembled) | `split_from_prior` (`854140`) | 2 | 4 | `CY2024`, `FY25`, `FY26-H1` | `import` | Partial (Import only, no export/monthly) |
| `28220010` | `critical_minerals` | Cobalt Oxides & Hydroxides | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `28254000` | `critical_minerals` | Nickel Oxides & Hydroxides | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `28273990` | `critical_minerals` | Specialty Metal Chlorides | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `75012000` | `critical_minerals` | Nickel Oxide Sinters & MHP | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `28053000` | `copper_alu_silver_ree` | Rare-Earth Metals | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `28469090` | `copper_alu_silver_ree` | Rare-Earth Compounds | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `71069100` | `copper_alu_silver_ree` | Silver Unwrought | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `74031100` | `copper_alu_silver_ree` | Refined Copper Cathodes | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `74040012` | `copper_alu_silver_ree` | Copper Waste & Scrap | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `76011010` | `copper_alu_silver_ree` | Unwrought Aluminium | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `76020010` | `copper_alu_silver_ree` | Aluminium Waste & Scrap | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `85051190` | `copper_alu_silver_ree` | Permanent Magnets (NdFeB) | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `85340000` | `ewaste_pcb` | Bare PCBs | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `85423100` | `ewaste_pcb` | Integrated Circuits | `one_to_one` | 0 | 0 | None | — | **GAP (No Data)** |
| `85492100` | `ewaste_pcb` | E-Waste (PCB Recovery) | `new_in_hs2022` (`854890`) | 0 | 0 | None | — | **GAP (No Data)** |

---

## 5. Data-Quality Findings

1. **Pre-4.5 Live Rows Missing Normalized Quantities & FX Columns (High):** All 10 live `CY2024` UN Comtrade rows in PostgreSQL have non-null `quantity` (`kg`) and `import_value_usd`, yet `normalized_qty_tonnes`, `unit_value_usd_per_t`, `fx_rate_used`, and `import_value_inr_crore` are `NULL` because they were ingested prior to Slice 4.5.1 and never backfilled.
2. **Illustrative Half-Year Period Sorts Ahead of Live Full Year (High):** In `trade_analytics.py`, `latest_period = sorted(all_periods, reverse=True)[0]` sorts `"FY26-H1"` ahead of `"CY2024"`, causing `compute_corridor_analytics` to summarize illustrative half-year rows (`unit_value = unknown`) instead of live `CY2024` rows.
3. **Half-Year `FY26-H1` Distorts Annual CAGR (High):** `_extract_period_year("FY26-H1")` maps `FY26-H1` (6 months, `frequency="annual"` in seed fixtures) to year `2026`, mixing illustrative 6-month totals with live 12-month `CY2024` totals (producing distorted CAGRs such as `+337.4%` for `28369100` and `-30.2%` for `85414300`).
4. **No Export, Monthly, or Partner-Disaggregated Rows Ingested Yet (High):** `trade_observations` contains `0` export rows, `0` monthly `YYYYMM` rows, and `0` partner-country breakdowns beyond `China` / `Rest of World` / `World (Total)`.
5. **Policy Baseline Pre-Validation & `is_illustrative=False` (Medium):** Baseline seeded `policy_regulations` (5 of 6 pre-marked `validated`) sit in PostgreSQL with `is_illustrative=False` despite being curated static summaries rather than freshly parsed gazette PDFs.
6. **Agent Naming Drift (Low):** `evidence_findings` contains both `agent_id="policy_and_regulatory"` (1 row) and `agent_id="policy_regulatory"` (1 row).
7. **Placeholder Source Proliferation (Low):** 6 `*_placeholder` records remain in `source_records` (`1` currently `stale_data`).

---

## 6. Trade Analytics Validation Results

Independent deterministic Python checks (`validate_analytics.py`) confirmed **100% mathematical accuracy** on isolated unit functions:
- `compute_cagr_pct(100, 121, 2)` -> `10.0%`; returns `None` cleanly for `start <= 0`, `end <= 0`, or `years <= 0`.
- `compute_hhi_from_values({"China": 70, "RoW": 30})` -> `5800.0` (0–10,000 scale); excludes non-positive inputs and returns `None` on empty/zero totals.
- `compute_rca_index(20, 200, 50, 1000)` -> `2.0`; returns `None` with explicit note when India/world denominators are missing.
- `compute_mirror_discrepancy_pct(110, 100)` -> `+10.0%`; returns `None` when partner export <= 0 or missing.
- `normalize_quantity_to_tonnes(2500, "kg")` -> `2.5 t` and `compute_unit_value_usd_per_t(10000, 2.5)` -> `$4,000.0/t`; non-mass units (`"pcs"`) cleanly skip mass normalization (`None`) without fabricating density.

**Integration Limitations:** Because `trade_analytics.py` mixes `FY26-H1` and `CY2024` in CAGR and chooses `FY26-H1` lexicographically as `latest_period`, dashboard analytics over mixed datasets are unreliable until period normalization and live-vs-illustrative isolation are fixed.

---

## 7. Research and Patent Source Validation

- **OpenAlex (`literature_scout.py` / `research_ingestion.py`):** Preserves DOI, canonical OpenAlex URL, publication date, UTC retrieval timestamp, SHA-256 hash, cursor state, and DOI deduplication cleanly in unit tests. Live sync (`POST /api/v1/ingestion/research/sync`) has not yet been executed against `api.openalex.org` into PostgreSQL (`0` live works stored). OpenAlex provides abstracts/metadata and open-access PDF links only where legally open; paywalled full text is not scraped.
- **Patents (`patent_and_filings.py`):** EPO OPS and USPTO PatentsView adapters validate API keys, hash responses, and skip cleanly when `EPO_OPS_KEY` / PatentsView keys are absent (`ADAPTER_ONLY`). No live patent records exist in PostgreSQL.
- **Corporate Filings (`patent_and_filings.py`):** Manual BSE/NSE/IPO filing import (`POST /api/v1/ingestion/filings/import`) enforces `access_mechanism="manual_import"`, `claim_type="company_claim"`, SHA-256 hash, and `status="needs_validation"`, verified in tests, with `0` live filings currently imported.

---

## 8. Policy Extraction Validation

- Deterministic parser (`extract_policy_signals`) accurately extracts 6/8-digit HS codes, `IS <digits>` BIS standards, and rate/duty terms (`BCD 0%`, `EPR`, `DVA`, `GWh`).
- Every parsed document is hashed (`sha256:`), linked to a `SourceRecordORM` (`access_mechanism="document_parse"`), and persisted with `review_status="needs_validation"` until a human reviewer calls `POST /api/v1/policy/regulations/{id}/review` (which writes an immutable `AuditEventORM` record).
- **Gaps:** No automated amendment/supersession graph links newer CBIC/CPCB/MNRE circulars to superseded notifications; and 5 baseline seeded policies default to `validated` without individual PDF attachment hashes (`content_hash="sha256:ref_..."`).

---

## 9. Database and Provenance Audit

- **Live vs. Illustrative Isolation:** All `trade_observations` (10 live vs. 15 illustrative) and `evidence_findings` (4 live vs. 22 illustrative) maintain explicit `is_illustrative` booleans.
- **No Silent Overwrites:** `trade_store` keys observations without silently mutating historical periods; `finding_review` preserves original `claim_text` and appends `AuditEventORM`.
- **100% Source Traceability:** `0` `evidence_findings` lack `source_id`, and `0` `source_records` lack `content_hash`.
- **Non-Destructive Deduplication:** `deduplication.py` flags duplicate clusters and conflicting claims side-by-side without deleting rows.
- **Sync Log Gap:** `external_sync_runs` currently has `0` persisted rows in PostgreSQL because live runs occurred before Slice 4.5.1 and subsequent test runs cleaned up after themselves; `src-reg-bis-qco` retains `last_sync_status="completed"` from a cleaned-up test.

---

## 10. Freshness and Operational Monitoring

- `compute_freshness_state` (`validation.py`) accurately evaluates `daily` (48h), `weekly` (10d), `monthly` (45d), and `annual` (400d) SLAs (`20` fresh, `1` `stale_data` in `source_records`).
- **Operational Gaps:**
  1. `external_source_registry` does not automatically compute "expected update overdue" when `last_sync_status="never_run"` (`10` of `12` sources).
  2. No background/scheduled sync orchestrator runs `daily`/`monthly` pulls; all syncs are manual HTTP triggers.
  3. **Recommended Cadence Alignment:** UN Comtrade monthly (`monthly` after UN ~45–60d reporting lag), Tradestat/DGCI&S (`monthly` manual CSV), RBI FX (`monthly`), OpenAlex & EPO OPS (`weekly` incremental cursor), CBIC/BIS/CPCB/MNRE/MHI (`weekly` / `monthly` gazette check).

---

## 11. Industrial Intelligence Readiness (Agents 4, 6, and 9)

| Target Agent | Verdict | What Exists Today | Critical Missing Data & Blockers |
|---|---|---|---|
| **Agent 6 — Critical Minerals & Materials** | **NOT READY (Blocked)** | 4 HS codes defined (`28220010`, `28254000`, `28273990`, `75012000`) + 8 Cu/Al/Ag/REE codes + Li corridors (`28369100`, `28252000`) | **0 observations** for Cobalt, Nickel, Graphite, Copper, Aluminium, Silver, and Rare Earths; no IBM/USGS/GSI domestic reserve datasets; no partner-country disaggregation beyond China/RoW |
| **Agent 9 — Policy & Regulatory Intelligence** | **PARTIALLY READY (Needs Corpus Depth)** | Schema, parser (`CPCB/MNRE/MHI/CBIC/BIS`), `needs_validation` audit workflow, 6 baseline regulations | Only 6 static baseline rules; no supersession/amendment linking; missing state-level industrial policies, PLI Solar/ACC tranche awards, and verified live CBIC tariff schedules per HS code |
| **Agent 4 — Green Energy** | **NOT READY (Solar Partial Only)** | `85414300` (Solar Modules) & `70071900` (Solar Glass) `CY2024` live imports + MNRE ALMM baseline | **0 observations** for Solar Silicon (`28046100`), Solar Cells (`85414200`), Encapsulants (`39201099`); no MNRE installed MW / CEA generation / green hydrogen / electrolyser datasets |

---

## 12. Prioritised Recommendations

1. **[P0 — Fix Analytics Period & Unit Backfill]** Normalize `latest_period` chronologically (preferring live full-year `CY`/`FY` over half-year `FY26-H1`), separate `FY26-H1` from annual CAGR, and run a deterministic backfill of `normalized_qty_tonnes`, `unit_value_usd_per_t`, and `import_value_inr_crore` on existing `CY2024` live UN Comtrade rows.
2. **[P0 — Broaden Live UN Comtrade Coverage]** Execute rate-limited live UN Comtrade sync across all **29** strategic HS codes (`2022–2024` annual + `2024` exports + top partner disaggregation), populating `external_sync_runs` cleanly.
3. **[P1 — Execute Live OpenAlex Sync & First Policy Gazette Imports]** Run `POST /api/v1/ingestion/research/sync` against live OpenAlex and parse verified CBIC/CPCB/MNRE PDF notifications via `/api/v1/ingestion/policy/parse`.
4. **[P1 — Clean Up Policy Audit Hygiene & Agent IDs]** Standardize `policy_and_regulatory` agent ID, set baseline seeded policy `is_illustrative=True` (or attach verified official gazette hashes), and clear synthetic test status from `src-reg-bis-qco`.
5. **[P2 — Prepare Agent 6 / 4 Domain Datasets]** Before starting Agent 6 or Agent 4, acquire Tradestat CSVs for Critical Minerals/Metals and public IBM/MNRE/CEA structured datasets.
