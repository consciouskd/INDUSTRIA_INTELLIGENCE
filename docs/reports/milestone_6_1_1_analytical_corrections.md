# INDUSTRIA INTELLIGENCE — Milestone 6.1.1: USGS Analytical Corrections

**Completion Date:** 2026-12-10  
**Scope:** Analytical correctness and deduplication performance corrections for **Agent 6: Critical Minerals & Materials Intelligence** (`USGS MCS 2025` vertical slice), with zero new external sources, zero new agents, and zero database migrations.

---

## 1. Analytical Corrections Implemented

### 1.1 Separate 2024 Estimated Production (`PROD_EST_ 2024`)
- **Files:** [usgs_mcs.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/usgs_mcs.py), [critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py), [domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py)
- **Implementation:** `PROD_EST_ 2024` is persisted via `_emit_usgs_metric_finding` as a distinct `EvidenceFindingORM` with `category="critical_mineral_production"`, `period="CY2024"`, `claim_type="estimate"`, and `force_estimated=True` — never overwriting `CY2023` production.
- **API & UI:** Exposed separately on `MineralSupplyMatrixItemSchema` (`world_production_2024_est_t`, `india_production_2024_est_t`) and rendered alongside `2023` in `/observatory`.

### 1.2 Strict `TYPE` Series Separation
- **Live `MCS2025_World_Data.csv` `TYPE` Inspection:**
  - `Copper`: `Mine production, recoverable copper content` vs. `Refinery production, copper`
  - `Silicon`: `Plant production, Ferosilicon, silicon content` vs. `Plant production, silicon metal`
  - `Cobalt`: `Mine production, cobalt content, estimated` / `Mine production, estimated`
  - `Aluminum`: `Smelter production, aluminum`
  - Remaining 7 strategic minerals (`Lithium`, `Manganese`, `Nickel`, `Rare earths`, `Silver`, `Tungsten`, `Vanadium`): single `Mine production, ...` series each.
- **Implementation:** `build_critical_minerals_matrix` groups strictly by `(mineral_slug, series_type)` (matching `EvidenceFindingORM` rows by `series_type` extracted from `evidence_excerpt_or_location`). Mine, Refinery, and Plant series are never combined when computing world totals, top producers, or producer shares.
- **Verified Separation in Live PostgreSQL:**
  - **Copper (`Mine production, recoverable copper content`):** World `2023: 22,600,000 t` / `2024e: 23,000,000 t`, Top Producer `Chile (23.2%)`, India `27,000 t` / `30,000 t`.
  - **Copper (`Refinery production, copper`):** World `2023: 27,000,000 t` / `2024e: 27,000,000 t`, Top Producer `China (44.4%)`, India `509,000 t` / `510,000 t`.
  - **Silicon (`Plant production, Ferosilicon, silicon content`):** Top Producer `China (70.1%)`, India `59,000 t` (`2023` & `2024e`).
  - **Silicon (`Plant production, silicon metal`):** Top Producer `China (84.8%)`, India `unknown`.

### 1.3 Attached `e`-Suffix Estimate Marker (`5260e`)
- **Implementation:** Updated `parse_usgs_numeric_token` in [usgs_mcs.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/usgs_mcs.py) to match `r"(?:\d\s*e\b|\be\b)"` on the raw token regardless of whether `PROD_NOTES` mentions `"estimated"`, plus `force_estimated` support for `*_EST_*` columns. Raw tokens (e.g., `5260e`) are preserved verbatim in `raw_value_text`.
- **Unit Tests:** Added explicit tests in [test_agent6_usgs.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_agent6_usgs.py) covering `"5260e"` without notes, `"5260e"` with notes, and plain numeric values without `e`.

### 1.4 Capacity Coverage Implemented (`CAP_2023` & `CAP_EST_ 2024`)
- **Implementation:** Rather than deferring capacity, `CAP_2023` (`period="CY2023"`, `claim_type="official_statistic"`) and `CAP_EST_ 2024` (`period="CY2024"`, `claim_type="estimate"`) are parsed from `MCS2025_World_Data.csv` (`14` strategic rows populated, primarily `Aluminum: Smelter production, aluminum`) and persisted as `category="critical_mineral_capacity"` findings.
- **Verified Live Output:** Aluminum capacity displays `78,300,000 t` (`2023`) and `78,400,000 t` (`2024e`) in `GET /api/v1/minerals/matrix` and `/observatory`.

### 1.5 Deduplication Performance Fix (`/api/v1/intelligence/duplicates`)
- **Root Cause Found During Live Browser Verification:** `detect_workspace_duplicates` in [deduplication.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/deduplication.py) paired distinct USGS country rows (`Chile` vs. `China`), periods (`CY2023` vs. `CY2024`), and series (`Mine` vs. `Refinery`) from the same canonical source, inflating `GET /api/v1/intelligence/duplicates` to `11.93 MB` and freezing `/observatory` in the browser.
- **Fix:** Excluded non-conflicting pairs with disjoint `geography`, distinct `period`, or distinct structured-dataset `(category, claim_type, evidence_excerpt_or_location)` from the same `source_id`, reducing the live payload from `11.93 MB` to **`14,054` bytes (`~14 KB`)** while preserving all conflict-linked pairs (`find-demo-004` / `find-demo-005`) and opportunity HS corridor clusters.

---

## 2. Live PostgreSQL Persistence & Idempotency Verification

- **Source:** ScienceBase `MCS2025_World_Data.csv` (`sha256:4cf9adcc5add0f2271b073569635e49adc51392326ac5225bb9d644b1bb11e28`)
- **Idempotency Test:** Repeated live sync after clearing old 6.1 rows yielded **`count_after_run1 = 493`**, **`count_after_run2 = 493`** (**0 duplicates**).
- **Exact Finding Breakdown in PostgreSQL (`493` total across `14` matrix series):**

| Category | Period | Claim Type | Live Rows |
| :--- | :--- | :--- | ---: |
| `critical_mineral_production` | `CY2023` | `official_statistic` | 133 |
| `critical_mineral_production` | `CY2023` | `estimate` | 42 |
| `critical_mineral_production` | `CY2024` | `estimate` | 175 |
| `critical_mineral_reserves` | `CY2024` | `official_statistic` | 115 |
| `critical_mineral_capacity` | `CY2023` | `official_statistic` | 14 |
| `critical_mineral_capacity` | `CY2024` | `estimate` | 14 |
| **Total** | | | **493** |

- **Withheld / Unavailable Preservation:** `19` `W` / `XX` / `NA` tokens remain strictly `NULL` (never converted to `0`).

---

## 3. Verification Matrix

| Check | Command / Route | Result |
| :--- | :--- | :--- |
| **Backend Lint** | `uv run --directory backend --no-sync ruff check .` | **Passed** (`All checks passed!`) |
| **Backend Tests** | `uv run --directory backend --no-sync pytest -v` | **78 / 78 Passed** (live PostgreSQL) |
| **Frontend Typecheck / Lint / Build** | `pnpm --dir frontend run typecheck && lint && build` | **Exited 0** (`10` routes compiled) |
| **Live Browser: `/observatory`** | `http://localhost:3000/observatory` | **Passed** — `0` console errors, `0` HTTP errors, `14` `TYPE` rows rendered, Copper & Silicon split, Aluminum capacity visible, `/intelligence/duplicates` `14,054` bytes |
| **Live Browser Regression Routes** | `/imports`, `/journey`, `/opportunities`, `/feasibility` | **Passed** — `200 OK`, `0` 4xx/5xx errors, live vs. illustrative & `unknown` gates preserved |

---

## 4. Files Changed
- [backend/app/connectors/usgs_mcs.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/usgs_mcs.py)
- [backend/app/agents/critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py)
- [backend/app/schemas/domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py)
- [backend/app/services/deduplication.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/deduplication.py)
- [backend/tests/test_agent6_usgs.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_agent6_usgs.py)
- [frontend/src/types/domain.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/types/domain.ts)
- [frontend/src/app/observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx)
- [docs/reports/milestone_6_1_usgs_vertical_slice.md](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/docs/reports/milestone_6_1_usgs_vertical_slice.md)
- [docs/reports/milestone_6_1_1_analytical_corrections.md](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/docs/reports/milestone_6_1_1_analytical_corrections.md)
