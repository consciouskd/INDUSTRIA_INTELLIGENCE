# INDUSTRIA INTELLIGENCE — Milestone 6.1: USGS Mineral Intelligence Vertical Slice

**Completion Date:** 2026-12-10  
**Scope:** First vertical slice of **Agent 6: Critical Minerals & Materials Intelligence**, reusing existing PostgreSQL canonical entities, source registry, evidence findings, audit events, and Observatory workflows.

---

## 1. Architecture & Components Delivered

1. **Source Registry Entry ([source_registry.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/source_registry.py))**
   - Registered `src-reg-usgs-mcs` (`USGS Mineral Commodity Summaries (MCS 2025 World Data)`, `domain="minerals"`, `access_mechanism="official_download"`, `license_classification="open_public"`, `cadence="annual"`).

2. **USGS MCS ScienceBase Connector ([usgs_mcs.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/usgs_mcs.py))**
   - Resolves ScienceBase item JSON (`6798fd34d34ea8c18376e8ee`) and downloads `MCS2025_World_Data.csv` (`1,250` total global rows).
   - Handles UTF-8 BOM (`\ufeffSOURCE`), spaced headers (`PROD_EST_ 2024`, `CAP_EST_ 2024`), and trailing whitespace in `COMMODITY` / `COUNTRY`.
   - Implements `parse_usgs_numeric_token`: preserves `W` (withheld), `XX` (not applicable), `NA` (not available), and em-dash (`—`) strictly as `None` (`NULL`), flags `e`/`estimated` entries (`claim_type="estimate"` vs `"official_statistic"`), and converts `thousand metric tons` (`* 1,000`) / `kilograms` (`/ 1,000`) to metric tonnes while preserving raw values and units.

3. **Agent 6 Vertical Slice ([critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py))**
   - `sync_usgs_mineral_intelligence`: Upserts `CanonicalEntityORM` (`ent-mat-usgs-<slug>`), `SourceRecordORM` (`src-usgs-mcs-2025-world`, SHA-256 hash, publication date `2025-01-31`, UTC `retrieved_at`), idempotent `EvidenceFindingORM` records keyed by `(mineral, country, series_type, metric)`, `ExternalSyncRunORM`, `AgentRunRecordORM`, and `AuditEventORM`.
   - Strictly separates `critical_mineral_production` (`CY2023`) from `critical_mineral_reserves` (`CY2024`, USGS Appendix C criteria, distinct from UNFC `G3`/`G4` resources). All imported findings enter with `status="needs_validation"` and `is_illustrative=False`.
   - `build_critical_minerals_matrix`: Computes per-mineral world production/reserves, top producer & share %, India domestic status (`None` / `not reported` when absent/withheld), withheld token counts, `needs_validation` counts, and cross-links to Agent 1 live `CY2024` HS imports.

4. **API & Observatory UI ([routes.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/api/routes.py), [domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py), [observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx))**
   - Exposed `POST /api/v1/ingestion/minerals/usgs-sync` and `GET /api/v1/minerals/matrix`, plus `"usgs_mcs_live"` in `AgentRunRecordSchema.source_mode`.
   - Added **Agent 6 · USGS Critical Minerals Supply Matrix** panel and live `"Sync Live USGS MCS 2025"` trigger inside `/observatory`.

---

## 2. Live USGS Ingestion & PostgreSQL Persistence Results

- **Source URL:** `https://www.sciencebase.gov/catalog/file/get/6798fd34d34ea8c18376e8ee?f=__disk__92%2Ff6%2F90%2F92f690853b1b1dc6a8000c1da24a7bbfd9f670d0`
- **Content Hash:** `sha256:4cf9adcc5add0f2271b073569635e49adc51392326ac5225bb9d644b1bb11e28`
- **Rows Parsed:** `193` strategic mineral rows -> **`277` idempotent findings** (`before=0`, `after_run1=277`, `after_run2=277` — **0 duplicates**).
- **Withheld / Unavailable Preservation:** `19` `W` / `XX` / `NA` cells kept strictly `NULL` (never zero).
- **11 Strategic Minerals Persisted:** `Aluminum` (`14`), `Cobalt` (`28`), `Copper` (`51`), `Lithium` (`23`), `Manganese` (`21`), `Nickel` (`21`), `Rare earths` (`31`), `Silicon` (`19`), `Silver` (`32`), `Tungsten` (`25`), `Vanadium` (`12`).

---

## 3. Verification Summary

- **Backend Lint & Tests:** `ruff check .` passed; `pytest -v` passed **`78 / 78`** against live PostgreSQL (including `test_agent6_usgs.py`).
- **Frontend Checks:** `tsc --noEmit`, `eslint .`, and `next build` exited `0` (10 routes compiled cleanly).
- **Live Browser Walkthrough (`http://localhost:3000/observatory` & regression routes):**
  - `/observatory` loaded with **0 console errors** and **0 HTTP 4xx/5xx responses** across all 8 API calls (`200 OK`), rendering all `11` minerals in `Agent 6 · USGS Critical Minerals Supply Matrix (11)`, `src-reg-usgs-mcs` in `External Source Governance Registry (13)`, and `Recent External Sync Runs`.
  - `/imports`, `/journey`, `/opportunities`, and `/feasibility` verified intact with HTTP 200.

---

## 4. Remaining Scope (Deferred by Design)
- `Graphite (natural)` did not match `MCS2025_World_Data.csv` exact `COMMODITY` naming/formatting in this pass (`11` of `12` target minerals ingested).
- Indian domestic datasets (IBM Indian Minerals Yearbook, GSI NGDR, NCMM/KABIL) and upstream HS additions (`26030000`, `26040000`, `26050000`, etc.) remain deferred to subsequent Agent 6 milestones.
