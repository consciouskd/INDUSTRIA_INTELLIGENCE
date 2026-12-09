# INDUSTRIA INTELLIGENCE — Milestone 6.2B: NCMM, Critical Mineral Auctions & KABIL Governance Integration

**Completion Date:** 2026-12-10  
**Scope:** Milestone 6.2B — Reusing existing `policy_ingestion.py`, `patent_and_filings.py`, `source_registry.py`, and Agent 6 canonical graph infrastructure to support **Ministry of Mines / NCMM frameworks**, **Critical Mineral Auction Blocks (`CL` vs `ML`, `G2/G3/G4`)**, and **KABIL overseas critical mineral disclosures**, all gated at `status="needs_validation"` with zero new database tables or schema migrations.

---

## 1. Components Delivered

1. **Source Registry ([source_registry.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/source_registry.py)):**
   - Registered `src-reg-minmines-ncmm` (**Ministry of Mines — NCMM & Critical Mineral Auctions**, `domain="policy"`, `access_mechanism="document_parse"`, `license_classification="open_public"`, `IMPORT_BASED`).
   - Registered `src-reg-kabil` (**KABIL (Khanij Bidesh India Ltd.) Overseas Mineral Disclosures**, `domain="minerals"`, `access_mechanism="document_parse"`, `license_classification="open_public"`, `IMPORT_BASED`).

2. **NCMM Policy Parsing Reuse ([policy_ingestion.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/policy_ingestion.py), [domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py)):**
   - Extended `PolicyAuthority` with `"MINISTRY_OF_MINES"` and `PolicyInstrumentType` with `"ncmm"` and `"mineral_auction"`.
   - Extended `parse_and_ingest_policy_document` to extract INR `₹ / crore` NCMM mission/recycling outlays alongside HS codes, persisting `PolicyRegulationORM` + `EvidenceFindingORM` at `review_status="needs_validation"`.

3. **Critical Mineral Auction Block Safeguards ([critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py), [routes.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/api/routes.py)):**
   - Added `POST /api/v1/ingestion/minerals/auction-block` (`ingest_ncmm_auction_block`).
   - Enforces `CL` (Composite Licence, `G3`/`G4` exploration-only -> `indian_mineral_resource` with explicit exploration-only warning) vs. `ML` (Mining Lease -> `indian_mineral_auction_block`, still gated at `needs_validation` without fabricating tonnage or mine output).
   - Rejects ambiguous/unmapped minerals with HTTP `422`.

4. **KABIL Overseas Disclosure Reuse ([patent_and_filings.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/patent_and_filings.py)):**
   - Extended `FilingImportRequest.filing_authority` with `"kabil_disclosure"` via `POST /api/v1/ingestion/filings/import`, routing to `src-reg-kabil`, `category="kabil_overseas_mineral_disclosure"`, `claim_type="company_claim"`, and `status="needs_validation"`.

5. **Observatory Integration ([observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx), [domain.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/types/domain.ts)):**
   - Added `MINISTRY_OF_MINES` to the Policy Registry authority filter bar and surfaced `NCMM Policies`, `Auction Blocks (CL/ML)`, and `KABIL Disclosures` counters inside the Agent 6.2 section.

---

## 2. Verification Results

| Check | Scope / Command | Result |
|---|---|---|
| **Backend Lint** | `uv run --directory backend --no-sync ruff check .` | **Passed** (`All checks passed!`) |
| **Backend Tests** | `uv run --directory backend --no-sync pytest -v` | **84 / 84 Passed** (`test_agent6_ncmm_kabil.py` + `test_agent6_ibm.py` + all 78 prior tests; registry count updated `15 -> 17` in `test_external_data_intelligence.py`) |
| **Frontend Typecheck / Lint / Build** | `pnpm --dir frontend run typecheck && lint && build` | **Exited 0** (`10` routes compiled cleanly) |
| **Live Browser: `/observatory`** | `http://localhost:3000/observatory` | **Passed** — `0` console errors, `0` HTTP 4xx/5xx errors across `34` requests; `External Source Governance Registry (17)`, `MINISTRY_OF_MINES` filter pill, and `NCMM Policies: 0`, `Auction Blocks (CL/ML): 0`, `KABIL Disclosures: 0` counters verified. |

---

## 3. Files Changed
- [backend/app/services/source_registry.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/source_registry.py)
- [backend/app/schemas/domain.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/schemas/domain.py)
- [backend/app/services/policy_ingestion.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/services/policy_ingestion.py)
- [backend/app/connectors/patent_and_filings.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/connectors/patent_and_filings.py)
- [backend/app/agents/critical_minerals.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/agents/critical_minerals.py)
- [backend/app/api/routes.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/app/api/routes.py)
- [backend/tests/test_agent6_ncmm_kabil.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_agent6_ncmm_kabil.py)
- [backend/tests/test_external_data_intelligence.py](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/backend/tests/test_external_data_intelligence.py)
- [frontend/src/types/domain.ts](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/types/domain.ts)
- [frontend/src/app/observatory/page.tsx](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/frontend/src/app/observatory/page.tsx)
- [docs/reports/milestone_6_2b_ncmm_kabil.md](file:///c:/Users/keyur/Desktop/INDUSTRIA_INTELLIGENCE/docs/reports/milestone_6_2b_ncmm_kabil.md)

---

## 4. Next Smallest Milestone
- **Milestone 6.2C:** GSI/NGDR manual MERT exploration report importer (`manual_import`, zero portal scraping/auth bypass) + side-by-side India Domestic vs. Global USGS Supply Dossier view.
