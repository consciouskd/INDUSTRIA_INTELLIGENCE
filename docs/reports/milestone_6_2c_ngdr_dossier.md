# INDUSTRIA INTELLIGENCE — Milestone 6.2C: GSI/NGDR Manual MERT Importer & India-vs-USGS Supply Dossier

**Completion Date:** 2026-12-10  
**Scope:** Milestone 6.2C — Completing the Agent 6.2 Indian Mineral Intelligence roadmap with a governed manual MERT importer for **GSI / National Geoscience Data Repository (NGDR)** (`restricted_portal`, zero auth bypass) and a side-by-side **India Domestic vs. Global USGS Supply Dossier** across all 12 strategic minerals, reusing existing PostgreSQL tables with zero schema migrations.

---

## 1. Components Delivered

1. **Source Registry ([source_registry.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/source_registry.py)):**
   - Registered `src-reg-gsi-ngdr` (**GSI — National Geoscience Data Repository (NGDR / MERT)**) with `domain="minerals"`, `access_mechanism="manual_import"`, `license_classification="restricted_portal"`, and `IMPORT_BASED` status.

2. **GSI / NGDR Manual MERT Importer ([critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py), [domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py), [routes.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/api/routes.py)):**
   - Exposed `POST /api/v1/ingestion/minerals/gsi-ngdr-import` (`ingest_gsi_ngdr_mert`).
   - Enforces that all NGDR `G1–G4` exploration reports remain **`indian_mineral_resource`** (`needs_validation`, `is_illustrative=False`), never auto-promoted to economically recoverable Reserves (even if a reserve UNFC code is supplied, it stays gated with a safeguard warning).
   - Creates `facility_cluster` `CanonicalEntityORM` nodes (`ent-cluster-ind-<state>-<block>`) when district or coordinates are provided, preserves suppressed/missing tonnage (`W`, `NA`, `XX`, `-`) strictly as `NULL`, and rejects ambiguous minerals with HTTP `422`.

3. **Side-by-Side India Domestic vs. Global USGS Supply Dossier ([critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py), [observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx), [domain.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/types/domain.ts)):**
   - Extended `GET /api/v1/minerals/india-status` with `gsi_ngdr_reports_count` and `india_vs_usgs_dossier` covering all 12 strategic minerals (`Lithium`, `Cobalt`, `Nickel`, `Natural Graphite`, `Rare Earths`, `Copper`, `Aluminum / Bauxite`, `Silicon / Quartz`, `Silver`, `Tungsten`, `Vanadium`, `Manganese`).
   - Renders `GSI/NGDR MERT` counter pill and the **India Domestic vs. Global USGS Supply Dossier (12)** table inside `/observatory`, keeping USGS `CY` contained-metal columns strictly separate from Indian `UNFC`/`FY`/`ore_tonnes` counts.

---

## 2. Verification Results

| Check | Scope / Command | Result |
|---|---|---|
| **Backend Lint** | `uv run --directory backend --no-sync ruff check .` | **Passed** (`All checks passed!`) |
| **Backend Tests** | `uv run --directory backend --no-sync pytest -v` | **85 / 85 Passed** (`test_agent6_gsi_ngdr.py` + `test_agent6_ncmm_kabil.py` + `test_agent6_ibm.py` + all 78 prior tests; registry count updated `17 -> 18` in `test_external_data_intelligence.py`) |
| **Frontend Typecheck / Lint / Build** | `pnpm --dir frontend run typecheck && lint && build` | **Exited 0** (`10` routes compiled cleanly after deduplicating the dossier JSX block) |
| **Live Browser: `/observatory`** | `http://localhost:3000/observatory` | **Passed** — `0` console errors, `0` HTTP 4xx/5xx errors across `34` requests; `External Source Governance Registry (18)` (incl. `GSI — National Geoscience Data Repository`), `GSI/NGDR MERT: 0`, and `India Domestic vs. Global USGS Supply Dossier (12)` verified. |

---

## 3. Files Changed
- [backend/app/services/source_registry.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/source_registry.py)
- [backend/app/schemas/domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py)
- [backend/app/agents/critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py)
- [backend/app/api/routes.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/api/routes.py)
- [backend/tests/test_agent6_gsi_ngdr.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_agent6_gsi_ngdr.py)
- [backend/tests/test_external_data_intelligence.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_external_data_intelligence.py)
- [frontend/src/types/domain.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/types/domain.ts)
- [frontend/src/app/observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx)
- [docs/reports/milestone_6_2c_ngdr_dossier.md](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/docs/reports/milestone_6_2c_ngdr_dossier.md)
