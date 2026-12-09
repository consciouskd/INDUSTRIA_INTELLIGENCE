# INDUSTRIA INTELLIGENCE — Milestone 6.2A: IBM Indian Mineral Data Ingestion Foundation

**Completion Date:** 2026-12-10  
**Scope:** Milestone 6.2A only — Source registration and controlled ingestion foundation for **IBM Indian Minerals Yearbook (IMYB)** and **IBM National Mineral Inventory (NMI)**, reusing existing PostgreSQL tables (`source_records`, `canonical_entities`, `evidence_findings`, `external_source_registry`, `external_sync_runs`, `agent_runs`, `audit_events`) with zero schema migrations and zero new agents.

---

## 1. Sources Registered & Live Accessibility Check

| Registry Key | Display Name | Official URL | Mechanism & License | Registry Status | Live Check Observation |
|---|---|---|---|---|---|
| `src-reg-ibm-myb` | IBM Indian Minerals Yearbook (IMYB) | `https://ibm.gov.in/IBMPortal/pages/Indian_Minerals_Yearbook` | `document_parse` · `open_public` | **`IMPORT_BASED`** | Portal returned HTTP `200`, routing IMYB 2024 through a data-liability disclaimer page (`information--data-liability-disclaimer--imyb--2024`) with no direct bulk REST API or static mineral-chapter PDF links in the HTML. |
| `src-reg-ibm-nmi` | IBM National Mineral Inventory (NMI — UNFC) | `https://ibm.gov.in/IBMPortal/pages/national_mineral_inventory_details` | `document_parse` · `open_public` | **`IMPORT_BASED`** | Portal returned HTTP `200`; quinquennial NMI summaries (`as on 01.04.2020` / `01.04.2015`) are published as PDFs with no machine-readable API. |

> **Honest Verification Boundary:** Because IMYB/NMI are PDF/document-based portals without a bulk machine API, **all Milestone 6.2A ingestion tests were verified using controlled representative fixtures (CSV, XLSX, and synthetic/scanned PDFs)**, while live PostgreSQL remains cleanly unpopulated (`0` IBM records) until an analyst uploads downloaded official IBM chapter files. Both sources remain **`IMPORT_BASED`**.

---

## 2. Analytical Safeguards & Ingestion Architecture Implemented

1. **8-Stage Separation ([ibm_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/ibm_minerals.py)):**
   - Strictly separates `occurrence`, `exploration_resource`, `classified_resource`, `recoverable_reserve`, `mine_production`, `installed_capacity`, `announced_capacity`, and `commercial_output` into distinct `EvidenceFindingORM.category` values (`indian_mineral_occurrence`, `indian_mineral_resource`, `indian_mineral_reserve`, `indian_mine_production`, `indian_processing_capacity`, `indian_announced_capacity`, `indian_commercial_output`).
2. **UNFC Safeguards (`validate_unfc_and_stage`):**
   - Enforces UNFC `111`, `121`, `122` for `recoverable_reserve` and `211`, `221`, `222`, `331`, `332`, `333`, `334` for `classified_resource` / `exploration_resource`.
   - Any attempt to label a `2xx`/`3xx` or `G3`/`G4` resource as `recoverable_reserve` triggers `manual_review_required=True` and an explicit UNFC safeguard warning. Missing UNFC codes are never inferred.
3. **Reporting Period & India-vs-USGS Isolation (`parse_indian_reporting_period`):**
   - Normalizes `FY2023-24`, `2023-24`, `FY24`, and NMI dates (`as on 01.04.2020` -> `as_on_2020-04-01`), while flagging `CY` labels on Indian IBM inputs as `ambiguous` for manual review.
   - Never overwrites or modifies existing USGS MCS `find-usgs-*` findings (`14` series / `493` findings remain intact in PostgreSQL).
4. **Unit Preservation & Ore vs. Contained-Metal Separation (`parse_ibm_numeric_and_unit`):**
   - Normalizes valid mass units (`tonnes`, `'000 tonnes`, `million tonnes`, `kg`) while preserving `raw_value_text`, `raw_unit`, and `material_basis` (`ore_tonnes`, `contained_metal_tonnes`, `concentrate_tonnes`, `unspecified`).
   - Suppressed/missing tokens (`W`, `NA`, `XX`, `-`, blank) remain strictly `NULL` (never `0`). Unrecognized units preserve raw values without conversion.
5. **Multi-Format Extraction & Scanned-PDF Routing:**
   - Supports structured JSON rows, CSV, XLSX (`openpyxl`), and PDF (`pypdf`). Scanned/image-only PDFs (insufficient text layer) and malformed PDFs automatically return `extraction_status="manual_review_required"` without inventing values.
6. **Idempotency & Changed-Document Detection ([critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py)):**
   - Re-ingesting the same document (`content_hash`) produces `document_changed=False` and `0` duplicate `SourceRecordORM` or `EvidenceFindingORM` rows.
   - A modified `content_hash` sets `document_changed=True`, preserves the prior `SourceRecordORM` (`canonical_url` suffixed with `#sha256=<hash>`), and records an `AuditEventORM` + `ExternalSyncRunORM`.
   - All imported findings enter with `status="needs_validation"` and `is_illustrative=False`.

---

## 3. API & Observatory Integration

- **Backend Endpoints ([routes.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/api/routes.py), [domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py)):**
  - `POST /api/v1/ingestion/minerals/ibm-import` — Controlled CSV/XLSX/PDF/JSON ingestion returning extraction status, content hash, document-changed flag, counts, warnings, and rejected reasons.
  - `GET /api/v1/minerals/india-status` — Exposes IMYB & NMI source status (`IMPORT_BASED`), last sync, reporting periods, imported counts, validation queue counts, extraction warnings, and imported findings.
- **Observatory UI ([observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx), [api.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/lib/api.ts), [domain.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/types/domain.ts)):**
  - Added compact **Agent 6.2A · IBM Indian Mineral Intelligence** section below the USGS Matrix with IMYB/NMI status cards, reporting-period & validation counters, empty state, and controlled `.csv`/`.pdf`/`.xlsx` upload trigger.

---

## 4. Verification Results

| Check | Scope / Command | Result |
|---|---|---|
| **Backend Lint** | `uv run --directory backend --no-sync ruff check .` | **Passed** (`All checks passed!`) |
| **Backend Tests** | `uv run --directory backend --no-sync pytest -v` | **83 / 83 Passed** (`test_agent6_ibm.py` 5/5 + all 78 existing tests) |
| **Frontend Typecheck / Lint / Build** | `pnpm --dir frontend run typecheck && lint && build` | **Exited 0** (`10` routes compiled cleanly) |
| **Live Browser: `/observatory`** | `http://localhost:3000/observatory` | **Passed** — `0` console errors, `0` HTTP 4xx/5xx errors across 43 requests; `Agent 6 · USGS Critical Minerals Supply Matrix (14)`, `Agent 6.2A · IBM Indian Mineral Intelligence (0)` (`IMPORT_BASED` cards), and `External Source Governance Registry (15)` all rendered cleanly. |

---

## 5. Files Changed
- [backend/pyproject.toml](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/pyproject.toml) & [backend/uv.lock](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/uv.lock) (`pypdf`, `openpyxl`)
- [backend/app/services/source_registry.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/source_registry.py) (`src-reg-ibm-myb`, `src-reg-ibm-nmi`)
- [backend/app/connectors/ibm_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/ibm_minerals.py)
- [backend/app/agents/critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py)
- [backend/app/schemas/domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py)
- [backend/app/api/routes.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/api/routes.py)
- [backend/tests/test_agent6_ibm.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_agent6_ibm.py)
- [backend/tests/test_external_data_intelligence.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_external_data_intelligence.py) (updated registry count `13 -> 15`)
- [frontend/src/types/domain.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/types/domain.ts)
- [frontend/src/lib/api.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/lib/api.ts)
- [frontend/src/app/observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx)
- [docs/reports/milestone_6_2a_ibm_ingestion.md](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/docs/reports/milestone_6_2a_ibm_ingestion.md)

---

## 6. Known Limitations & Next Steps
- **PDF Table Extraction Scope:** Complex multi-column IMYB PDFs without pipe-delimited text rows route conservatively to `manual_review_required` rather than guessing; analysts can export verified chapter tables to CSV/XLSX for deterministic import.
- **Deferred (Excluded by Milestone 6.2A Scope):** NCMM/Ministry of Mines policy ingestion, e-auctions, KABIL announcements (Milestone 6.2B), and GSI/NGDR MERT manual imports (Milestone 6.2C).
