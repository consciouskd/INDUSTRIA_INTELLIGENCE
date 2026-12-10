# INDUSTRIA INTELLIGENCE — Cycle 1 Integration Audit & Acceptance Planning

**Audit Date:** 2026-12-10  
**Scope:** Critical end-to-end integration, data-quality, financial, and UI/UX audit against `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` v1.1, `AGENTS.md`, `.agents/rules/`, and ADRs 0001–0005.  
**Audit Rule:** Read-only assessment and acceptance planning; zero features, migrations, or code fixes applied during this audit.

---

## 1. Executive Summary

**Overall Cycle 1 Verdict: PARTIAL — Core Governance & Deterministic Foundations Verified; End-to-End Live Data Continuity & Observatory Performance Require Targeted Remediation Before Cycle 2.**

INDUSTRIA INTELLIGENCE has successfully built its modular monolith foundation (`FastAPI + PostgreSQL + Next.js`), strict `needs_validation` and `insufficient_evidence` governance gates, deterministic INR Feasibility Lab (`unknown` preserved, never silent zeros), and live ingestion for **UN Comtrade (`1,384` trade rows)**, **USGS MCS (`493` findings)**, and **OpenAlex (`20` findings)**. All `85/85` automated backend tests, `ruff`, `tsc --noEmit`, `eslint`, and `next build` pass cleanly.

However, critical inspection of the **live PostgreSQL database** and a **full 8-route live browser walkthrough** reveals that the platform has **not yet achieved a fully live, non-illustrative end-to-end workflow**:
1. **Downstream Layers Remain 100% Illustrative in Live DB:** `process_routes` (`8/8`), `material_market_links` (`13/13`), `opportunities` (`7/7`), and `financial_scenarios` (`5/5`) all have **`0` live rows** (`is_illustrative=True`).
2. **`/observatory` Browser Renderer Freeze (CRITICAL UI DEFECT):** Rendering `573` findings + `247` agent runs + USGS Matrix + India Dossier + `18` registry items in one unpaginated client render froze the Chromium renderer thread (`OP_TIMEOUT` >30s) during the 8-route walkthrough.
3. **Cross-Page Trade Metric Inconsistencies:** HS `85076000`, `28369100`, and `28252000` display conflicting totals and China shares across `/`, `/imports`, `/journey`, and `/opportunities/[id]` due to mixing `CY2024` snapshots, `CY2022..FY26-H1` aggregates, and `[DEMO]` illustrative copy.
4. **14 of 18 External Sources `never_run` in Live DB:** Including all 5 Indian mineral sources (`IBM IMYB`, `IBM NMI`, `GSI/NGDR`, `Ministry of Mines/NCMM`, `KABIL`), `Tradestat`, `DGCI&S`, `CPCB`, `MNRE`, `MHI`, `CBIC`, `BSE/NSE`, `EPO OPS`, and `RBI FX`.

---

## 2. Original Project Objective vs. Current Implementation

| v1.1 Product Principle / Objective | Current State | Assessment |
|---|---|---|
| **Evidence before opinion (traceable provenance)** | `0` orphan findings in PostgreSQL (`573/573` resolve to `44` `source_records`). | **PASS** |
| **Facts vs. estimates & live vs. illustrative separation** | `is_illustrative` column enforced across DB; however, UI header/banner phase labels conflict (`Phase 1` vs `Phase 0` vs `Phase 2` vs `Phase 4`). | **PARTIAL** |
| **No fabricated economics (`unknown` preserved)** | CAPEX, OPEX, margin, NPV, IRR remain `unknown` where unsourced; `insufficient_evidence` blocks unvalidated promotion. | **PASS** |
| **10-agent modular monolith (incremental vertical slices)** | Agents 1, 2, 3, 6 (USGS + India 6.2), 7 (OpenAlex/patents), 8 (Feasibility), and 9 (Policy) implemented cleanly; Agents 4 (Green Energy) & 5 (AI/Robotics) & 10 (Market) deferred to Cycle 2+. | **PARTIAL** (by design) |
| **Interactive exploration (not static KPI walls)** | Interactive Sankey (`/imports`), React Flow (`/journey`), tornado sensitivity (`/feasibility`), and Research Canvas (`/canvas`) work cleanly; `/observatory` freezes under live finding volume. | **PARTIAL** (UI defect) |

---

## 3. Agent-by-Agent Assessment

### Agent 1 — Import Intelligence (`PARTIAL`)
- **Verified:** `1,384` live UN Comtrade observations (`1,342` `CY2022–CY2024` across all `29` strategic HS codes + `42` monthly `202407–202409` across `5` codes) alongside `15` illustrative `[DEMO]` rows. All 7 Li-ion/LFP HS codes have live `CY2024` data (`85076000`: `$2,795.94M`, `38011000`: `$57.35M`, `25041090`: `$42.18M`, `28254000`: `$30.36M`, `28252000`: `$22.40M`, `28369100`: `$10.98M`, `28220010`: `$8.86M`).
- **Gaps:** `Tradestat`, `DGCI&S`, and `RBI FX` have `0` live runs (`never_run`). Cross-page metric discrepancies exist between `/imports` Corridor Analytics and `/journey` (see §9).

### Agent 6 — Critical Minerals Intelligence (`PARTIAL`)
- **Verified:** `493` live USGS MCS 2025 findings across `14` distinct `(commodity, TYPE)` series (`133` `CY2023` prod, `42` `CY2023` est, `175` `CY2024` est, `115` `CY2024` reserves, `28` capacity), `19` `W`/`XX`/`NA` tokens preserved as `NULL`, `0` duplicates. Milestones `6.2A/B/C` (IBM IMYB/NMI, NCMM/auctions, KABIL, GSI/NGDR MERT, India-vs-USGS dossier) implemented and verified in `16` automated tests.
- **Gaps:** All 5 Indian mineral sources remain `never_run` (`0` live Indian findings in PostgreSQL). Agent 6 `ent-mat-usgs-*` entities are linked to Agent 1 via `MINERAL_TO_HS_CODES` in Python rather than persisted `MaterialMarketLinkORM` edges in the canonical graph.

### Agent 2 — Recycling Intelligence (`PARTIAL`)
- **Verified:** 3 Li-ion/LFP recycling routes (`Direct LFP` TRL 5/pilot, `Hydromet` TRL 8/commercial, `Pyromet+Slag` TRL 9/commercial) plus Solar PV route; conflicting recovery claims (`88%` vs `74%`) preserved side-by-side; CAPEX/OPEX/energy/water kept `unknown`.
- **Gaps:** All `8` `process_routes` and all `8` `advanced_recycling` findings in live PostgreSQL are **`is_illustrative=True`** (`live=0`).

### Agent 3 — Manufacturing Opportunity Intelligence (`PARTIAL`)
- **Verified:** 4 prioritised manufacturing candidates (`Li2CO3/LiOH` polishing, `FePO4/pCAM`, `LFP CAM`, `LFP Cell`) connected to Agent 1 live Comtrade imports and Agent 2 purity/qualification gates; all 4 correctly gated at `insufficient_evidence` (`25%` confidence, CAPEX/OPEX/Margin `unknown`).
- **Gaps:** All `5` `manufacturing_opportunity` findings, `13/13` `material_market_links`, and `7/7` `opportunities` in PostgreSQL are **`is_illustrative=True`** (`live=0`).

### Opportunity Governance & Deduplication (`PASS` with Observatory UI Caveat)
- **Verified:** `536` `needs_validation` vs `37` `validated` findings; non-destructive deduplication (`auto_merged_count=0`, `/api/v1/intelligence/duplicates` fixed to `14 KB`); `insufficient_evidence` approval gates and mandatory override audit trails verified in `test_phase3_governance.py`.

### Feasibility Lab (`PASS`)
- **Verified:** Deterministic constant FY26 INR DCF, NPV, IRR (with no-root & multi-sign-change diagnostics), working-capital conservation, break-even, and tornado sensitivity verified in `test_feasibility_engine.py`. Sourced benchmarks (`USD/INR = 84`, `CAPEX = unknown`, `EBITDA Margin = unknown`, `Power Tariff = unknown`) remain strictly separated from user assumptions and calculated outputs. All `5` saved scenarios in DB are illustrative baselines (`insufficient_data`).

---

## 4. End-to-End Lithium/LFP Workflow Trace (Live DB + API)

| Stage | Persisted Data in Live PostgreSQL | Live vs. Illustrative | Continuity & Gap |
|---|---|---|---|
| **1. Battery Imports (Agent 1)** | `trade_observations`: `85076000` (`$2,795.94M`), `38011000` (`$57.35M`), `25041090` (`$42.18M`), `28254000` (`$30.36M`), `28252000` (`$22.40M`), `28369100` (`$10.98M`), `28220010` (`$8.86M`) | **LIVE** (`CY2024`) | **Discrepancy:** `/journey` shows `$2,887.6M` (88.4% China) vs prose `$2.79B` (91.3% China) vs `[DEMO]` `$2,395M` (76.0%). |
| **2. Critical Minerals (Agent 6)** | `493` USGS findings (`Li`, `Co`, `Ni`, `Mn`, `Cu`, `Al`, `Si`, `Ag`, `W`, `V`, `REE`) | **LIVE (Global USGS)** / **0 Live Indian** | Missing `Natural Graphite` in USGS; `0` live IBM/NGDR/NCMM/KABIL rows; no `MaterialMarketLinkORM` edges from `ent-mat-usgs-*`. |
| **3. Recycling Feedstock & Recovery (Agent 2)** | `process_routes` (`8` rows), `evidence_findings` (`8` rows) | **ILLUSTRATIVE ONLY** | Purity/recovery conflicts preserved; CAPEX/OPEX `unknown`. |
| **4. Cathode/Cell Manufacturing (Agent 3)** | `opportunities` (`4` mfg rows), `material_market_links` (`13` rows) | **ILLUSTRATIVE ONLY** | Consumes Agent 1 live HS numbers in `/journey`, but `opportunities` & `links` remain `is_illustrative=True`. |
| **5. Approval & Feasibility (Gov + Phase 4)** | `opportunity_scores` (`7` rows), `financial_scenarios` (`5` rows) | **ILLUSTRATIVE ONLY** | Correctly gated (`insufficient_evidence`, `NPV/IRR = unknown`). |

---

## 5. Data Quality & Source Reliability Findings

- **Live Verified Sources (4 of 18):** `src-reg-un-comtrade`, `src-reg-usgs-mcs`, `src-reg-openalex`, `src-reg-bis-qco`.
- **Registered `never_run` Sources (14 of 18):** `src-reg-ibm-myb`, `src-reg-ibm-nmi`, `src-reg-gsi-ngdr`, `src-reg-minmines-ncmm`, `src-reg-kabil`, `src-reg-tradestat`, `src-reg-dgcis`, `src-reg-cpcb-epr`, `src-reg-mnre-almm`, `src-reg-mhi-pli-acc`, `src-reg-cbic-tariff`, `src-reg-bse-nse`, `src-reg-epo-ops`, `src-reg-rbi-fx`.
- **Provenance Integrity:** `0` orphan `evidence_findings`; `NULL` preserved cleanly for `W`/`XX`/`NA` (`19` USGS cells) and missing financial inputs.
- **Data Anomaly Observed in `/imports`:** HS `85492100` renders `$0.0M` imports alongside `$1,869,583/t` unit value (likely small non-zero imports rounded to `$0.0M` paired with tiny denominator quantity).

---

## 6. Integration & UI Verification (8-Route Browser Walkthrough)

| Route | HTTP / Console | Status | Observed Findings & Issues |
|---|---|---|---|
| `/` (Command Centre) | `200 OK` / `0` errors | **PASS (Minor Issues)** | `7` opportunities (`2` scored, `5` gated); `536` findings awaiting validation. Header `Phase 1` conflicts with `Illustrative Phase 0`; mfg cards unsorted (`3, 4, 2, 1`). |
| `/imports` | `200 OK` / `0` errors | **PASS (Minor Issues)** | `29` corridors (`Live Data` badges), `10` `[DEMO]` rows. Header `Phase 1` vs banner `Phase 2`; `28369100`/`28252000` totals lower than `/journey` CY2024; nav wraps at 1280px. |
| `/journey` | `200 OK` / `0` errors | **PASS (Minor Issues)** | `Live UN Comtrade + Curated Tech Benchmarks` badge; React Flow + 8-stage hydromet + 4 gated priorities render cleanly. Prose (`$2.79B / 91.3%`) vs node (`$2887.6M / 88.4%`); `1 findings` typo. |
| `/opportunities` | `200 OK` / `0` errors | **PASS (Minor Issues)** | `7 of 7` cards match `/`. `opp-mfg-lfp-pcam-precursor` lists only `28369100` (vs `28369100 + 28252000` on `/journey`); unsorted priorities. |
| `/opportunities/opp-li-blackmass-hydromet` | `200 OK` / `0` errors | **PASS (Minor Issues)** | `77.3 / 100`, `61%` conf, `2` missing dims (`no_evidence`), `6` linked findings (`1 stale_data`). Score rationale cites `[DEMO] 76% China` instead of live CY2024. |
| `/feasibility` | `200 OK` / `0` errors | **PASS** | `unknown` preserved across Layer 1/2/3; `USD/INR = 84`; saved `fin-demo-hydromet-base` (`insufficient_data`). Minor phase-label mismatch (`Phase 1` / `Phase 4` / `Phase 0`). |
| `/observatory` | `200 OK` / Hung | **FAIL (Blocker)** | All `9` API endpoints returned `200 OK`, then Chromium renderer froze (`OP_TIMEOUT` >30s) rendering `573` findings + `247` runs + USGS/India tables. Could not verify UI DOM post-load. |
| `/canvas` | `200 OK` / `0` errors | **PASS (Slow Load)** | Initial `goto` exceeded 10s timeout; once settled, `0` HTTP/console errors (`Pins: 0`, `Notes: 0`). |

---

## 7. Financial & Automated Test Validation

- **Backend Lint:** `uv run --directory backend --no-sync ruff check .` — **Passed** (`All checks passed!`).
- **Backend Suite:** `uv run --directory backend --no-sync pytest -v` — **`85 / 85 Passed`** (live PostgreSQL + isolated SQLite fixtures), including closed-form DCF, NPV, IRR sign-change/no-root diagnostics, working-capital conservation, break-even, tornado monotonicity, and UNFC/Comtrade/governance checks.
- **Frontend Checks:** `pnpm --dir frontend run typecheck`, `lint`, and `next build` — **Exited `0`** (`10` routes compiled).

---

## 8. Cycle 1 Acceptance Matrix

| Workflow Area | Status | Missing / Defect | Business Impact | Evidence Required to Close |
|---|---|---|---|---|
| **Agent 1: Import Intelligence** | **PARTIAL** | Conflicting HS totals/shares across `/imports`, `/journey`, and `/opportunities/[id]`; `Tradestat`/`DGCI&S` `never_run`. | Users see `76%`, `88.4%`, and `91.3%` China share for `85076000` depending on page. | Reconcile period/partner filtering across endpoints & UI; run live `Tradestat` CSV import. |
| **Agent 6: Critical Minerals** | **PARTIAL** | `0` live Indian IBM/NGDR/NCMM/KABIL rows in DB; no `MaterialMarketLinkORM` edges to Agent 1/2/3; USGS missing `Natural Graphite`. | India domestic vs. global dossier shows `0` across all Indian columns in live DB. | Import verified IMYB 2024 & NMI 2020 data; add canonical graph links from `ent-mat-usgs-*`. |
| **Agent 2: Recycling Intelligence** | **PARTIAL** | `8/8` routes and `8/8` findings remain `is_illustrative=True`. | Recycling yields/TRL are curated fixtures rather than live verified literature/plant benchmarks. | Link OpenAlex/verified plant benchmarks into non-illustrative `ProcessRouteORM` records. |
| **Agent 3: Manufacturing Opportunity** | **PARTIAL** | `7/7` opportunities & `13/13` links remain `is_illustrative=True`; priority sorting & HS list mismatch. | Manufacturing candidates are illustrative until sourced CAPEX/OPEX/market data is attached. | Ingest sourced incumbent/PLI/market benchmarks and sort priority cards deterministically. |
| **Governance & Deduplication** | **PASS** | Minor: `[DEMO]` score rationales still surface alongside live trade data. | Governance gates & audit trails work reliably and block unverified promotion. | Refresh score rationales after live evidence validation. |
| **Feasibility Lab (Phase 4)** | **PASS** | `0` live non-illustrative financial scenarios saved yet. | Deterministic INR math is sound and never fabricates missing inputs. | Save an analyst-reviewed scenario with sourced cluster/CAPEX quotes. |
| **Agent Observatory UI (`/observatory`)** | **FAIL** | Client-side React renderer freezes (`OP_TIMEOUT`) when rendering `573+` findings and `247` runs. | Analysts cannot inspect findings, duplicate clusters, or India Mineral Dossier in browser. | Add backend/UI pagination (`limit`/`offset` or tab/filter virtualization) on `/observatory`. |
| **Research Canvas (`/canvas`)** | **PASS** | Slow initial load (>10s) due to fetching all `573` findings upfront. | Usable once loaded, but degrades as finding count grows. | Paginate `/api/v1/findings` or use server-side search in `/canvas`. |

---

## 9. Critical Defects & Risks

1. **[P0 — FAIL] `/observatory` Renderer Freeze:** Fetching and rendering `573` findings (`973 KB`) + `247` agent runs unpaginated in React freezes Chromium (`OP_TIMEOUT`). Same root cause slows `/canvas` (>10s).
2. **[P1 — PARTIAL] Cross-Page HS `85076000` / `28369100` / `28252000` Metric Drift:** `/journey` Priority 4 prose (`$2.79B / 91.3%`) disagrees with its own graph node (`$2,887.6M / 88.4%`), `/imports` Corridor Analytics (`28369100 = $11.0M`), and `/opportunities/[id]` (`[DEMO] 76%`).
3. **[P1 — PARTIAL] Illustrative-to-Live Gap on Agents 2 & 3:** `100%` of `process_routes`, `material_market_links`, `opportunities`, and `financial_scenarios` in live PostgreSQL are still `is_illustrative=True`.
4. **[P2 — PARTIAL] Inconsistent Phase Badges & Minor UI Bugs:** Header `Phase 1` vs `Phase 0`/`Phase 2`/`Phase 4` labels; unsorted Priority `3, 4, 2, 1` cards; `opp-mfg-lfp-pcam-precursor` missing `HS 28252000` on `/opportunities`; `85492100` `$0.0M` import display with `$1.87M/t` unit value; `1 findings` grammar; top nav wrap at 1280px.

---

## 10. Prioritised Remediation Plan (Cycle 1 Closeout)

1. **REM-C1-01 (P0):** Paginate `/api/v1/findings` and `/api/v1/agents/runs` (default `limit=50`, server-side filters) and virtualize/paginate tables in `/observatory` and `/canvas`; re-verify `/observatory` loads in `<2s` and `India Domestic vs. Global USGS Supply Dossier (12)` renders once.
2. **REM-C1-02 (P1):** Reconcile Agent 1 HS metric calculations across `/imports` Corridor Analytics, `/journey` graph/prose, and `/opportunities/[id]` so period scope (`CY2024` vs multi-year) and partner exclusions (`World` vs `Rest of World` vs `China`) match everywhere.
3. **REM-C1-03 (P1):** Populate live Indian mineral baseline records (`IMYB 2024` / `NMI 2020` / `NCMM` / `KABIL`) via governed 6.2 importers and add `MaterialMarketLinkORM` edges connecting Agent 6 `ent-mat-usgs-*` nodes into the canonical chain.
4. **REM-C1-04 (P2):** Fix UI consistency items (unified `Phase` / `Live vs Illustrative` badge logic, sort Agent 3 cards by `priority_rank`, sync `HS 28252000` on `opp-mfg-lfp-pcam-precursor`, format sub-`$0.1M` imports as `<$0.1M` or `2` decimals, fix `1 finding` pluralization, prevent 1280px nav wrap).

---

## 11. Final Cycle 1 Acceptance Recommendation

**Recommendation: CONDITIONAL ACCEPTANCE — Remediate `REM-C1-01` (Observatory freeze) and `REM-C1-02` (Cross-page Agent 1 metric alignment) before starting Cycle 2 (Agents 4, 5, 10 or Solar PV/E-waste expansion).**

The platform's architecture, data governance, UNFC/USGS safeguards, and deterministic financial engine are production-grade and thoroughly tested (`85/85` backend tests, `0` build errors). Closing the `/observatory` render freeze and reconciling the displayed `CY2024` vs multi-period trade figures will make Cycle 1 clean, consistent, and ready for Cycle 2 expansion.
